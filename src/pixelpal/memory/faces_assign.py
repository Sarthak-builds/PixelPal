"""Faces to people, one new face at a time (ADR 0011; architecture.md section 7.1).

Concept: incremental core-point clustering (Immich `person.service.ts`) with exemplar sets, not
centroids. A face joins the person whose exemplar is nearest. A face with enough close, unassigned
neighbours starts a new hidden person. Any other face waits for a later call. Nothing here merges
persons, and a face that already has an assignment row (model or user) is never touched.

`not_this_person` follows `merged_into`. Limit: after a forced re-cluster an empty model person is
rebuilt under a new id, so an exclusion that named it no longer matches. There are no anchors to
carry it over; the face can join the rebuilt person again.

Distances are cosine distance (1 - similarity), as vec0 reports them. Scores are cosine similarity.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np
import sqlcipher3
from numpy.typing import NDArray

from pixelpal.config import Settings
from pixelpal.db.sql import load_sql
from pixelpal.db.writer import Writer
from pixelpal.times import utc_text

FaceId = tuple[str, int]  # (content_hash, face_index): the stable key of a face
Vector = NDArray[np.float32]

# How many neighbours the KNN returns. Wider than min_faces so a second-best person can show up.
KNN_K = 10
DEFAULT_MAX_EXEMPLARS = 20  # used only by the assign_face correction, which has no params


@dataclass(frozen=True)
class Assignment:
    face: FaceId
    outcome: str  # 'joined' | 'created' | 'deferred' | 'skipped'
    person_id: int | None = None
    margin: float | None = None
    needs_review: bool = False


@dataclass(frozen=True)
class AssignParams:
    """Assignment knobs. No defaults here: `Settings` is the one source (CLAUDE.md section 8)."""

    max_dist: float  # cosine distance, 1 - faces_match_cosine_min
    min_faces: int
    margin_min: float
    max_exemplars: int

    @classmethod
    def from_settings(cls, settings: Settings) -> "AssignParams":
        return cls(
            max_dist=settings.faces_max_dist,
            min_faces=settings.faces_min_faces,
            margin_min=settings.faces_margin_min,
            max_exemplars=settings.faces_exemplars_max,
        )


def face_key(face: FaceId) -> str:
    return f"{face[0]}:{face[1]}"


def split_key(key: str) -> FaceId:
    content_hash, index = key.rsplit(":", 1)
    return content_hash, int(index)


def person_scores(vector: Vector, exemplars: dict[int, list[Vector]]) -> list[tuple[int, float]]:
    """Each person's best cosine similarity to their exemplars, best first. Vectors are unit."""
    scored = [
        (person_id, float(max(vector @ e for e in vectors)))
        for person_id, vectors in exemplars.items()
        if vectors
    ]
    return sorted(scored, key=lambda item: item[1], reverse=True)


def margin_of(scores: list[tuple[int, float]]) -> float:
    """Best score minus second-best. With one candidate the second-best is 0."""
    if not scores:
        return 0.0
    second = scores[1][1] if len(scores) > 1 else 0.0
    return scores[0][1] - second


def _load_vector(conn: sqlcipher3.Connection, face: FaceId) -> Vector | None:
    row = conn.execute(load_sql("internal/select_face_vector.sql"), (face_key(face),)).fetchone()
    return None if row is None else np.frombuffer(row[0], dtype=np.float32)


def _exemplars(conn: sqlcipher3.Connection, person_ids: set[int]) -> dict[int, list[Vector]]:
    sql = load_sql("internal/select_exemplar_vectors.sql")
    return {
        pid: [np.frombuffer(r[0], dtype=np.float32) for r in conn.execute(sql, (pid,)).fetchall()]
        for pid in person_ids
    }


def _neighbours(
    conn: sqlcipher3.Connection, face: FaceId, vector: Vector, max_dist: float
) -> list[FaceId]:
    rows = conn.execute(
        load_sql("internal/knn_clustered_faces.sql"), (vector.tobytes(), KNN_K)
    ).fetchall()
    return [split_key(k) for k, d in rows if d <= max_dist and split_key(k) != face]


def _candidate_persons(conn: sqlcipher3.Connection, neighbours: list[FaceId]) -> set[int]:
    sql = load_sql("internal/select_active_person_of_face.sql")
    found: set[int] = set()
    for neighbour in neighbours:
        row = conn.execute(sql, neighbour).fetchone()
        if row is not None:
            found.add(int(row[0]))
    return found


def _is_core(conn: sqlcipher3.Connection, neighbours: list[FaceId], min_faces: int) -> bool:
    """Core point: the face plus enough close faces that no person owns yet."""
    sql = load_sql("internal/select_face_assignment.sql")
    free = sum(1 for n in neighbours if conn.execute(sql, n).fetchone() is None)
    return free + 1 >= min_faces


def _new_person(conn: sqlcipher3.Connection, now: str) -> int:
    person_id = conn.execute(load_sql("internal/insert_person.sql"), (now,)).lastrowid
    assert person_id is not None
    return person_id


def final_person(conn: sqlcipher3.Connection, person_id: int) -> int | None:
    """Follow tombstones to the live person. None when the person does not exist."""
    sql = load_sql("internal/select_person_merge.sql")
    seen: set[int] = set()
    while person_id not in seen:
        seen.add(person_id)
        row = conn.execute(sql, (person_id,)).fetchone()
        if row is None:
            return None
        if row[0] is None:
            return person_id
        person_id = int(row[0])
    return None  # a merge cycle: treat as no target


def _excluded(conn: sqlcipher3.Connection, face: FaceId) -> set[int]:
    """Persons the owner ruled out, each followed to its live merge target.

    A merge after the exclusion must not undo it: if A was excluded and A is merged into B, then
    B is excluded too. Both the named person and its target are returned.
    """
    rows = conn.execute(load_sql("internal/select_excluded_persons.sql"), face).fetchall()
    named = {int(r[0]) for r in rows if r[0] is not None}
    live = {final_person(conn, pid) for pid in named}
    return named | {pid for pid in live if pid is not None}


def _record(
    conn: sqlcipher3.Connection,
    face: FaceId,
    person_id: int,
    *,
    margin: float | None,
    needs_review: bool,
    params: AssignParams,
    now: str,
) -> None:
    conn.execute(
        load_sql("internal/insert_face_assignment.sql"),
        (*face, person_id, margin, int(needs_review), now),
    )
    held = conn.execute(load_sql("internal/count_person_exemplars.sql"), (person_id,)).fetchone()
    if held[0] < params.max_exemplars:
        conn.execute(load_sql("internal/insert_exemplar.sql"), (person_id, face_key(face), now))
    faces = conn.execute(load_sql("internal/count_person_faces.sql"), (person_id,)).fetchone()
    if faces[0] >= params.min_faces:
        conn.execute(load_sql("internal/set_person_visible.sql"), (person_id,))


def _assign_one(
    conn: sqlcipher3.Connection, face: FaceId, params: AssignParams, now: str
) -> Assignment:
    if conn.execute(load_sql("internal/select_face_assignment.sql"), face).fetchone():
        return Assignment(face, "skipped")  # already has a row: model rows stay, user rows win
    vector = _load_vector(conn, face)
    if vector is None:
        return Assignment(face, "skipped")  # not clustered
    neighbours = _neighbours(conn, face, vector, params.max_dist)
    persons = _candidate_persons(conn, neighbours) - _excluded(conn, face)
    scores = [
        s for s in person_scores(vector, _exemplars(conn, persons)) if 1.0 - s[1] <= params.max_dist
    ]
    if scores:
        margin = margin_of(scores)
        review = margin < params.margin_min
        _record(
            conn, face, scores[0][0], margin=margin, needs_review=review, params=params, now=now
        )
        return Assignment(face, "joined", scores[0][0], margin, review)
    if _is_core(conn, neighbours, params.min_faces):
        person_id = _new_person(conn, now)
        _record(conn, face, person_id, margin=None, needs_review=False, params=params, now=now)
        return Assignment(face, "created", person_id)
    return Assignment(face, "deferred")


def assign_faces(
    conn: sqlcipher3.Connection, face_ids: list[FaceId], params: AssignParams, *, now: str
) -> list[Assignment]:
    """Assign each face in order, on the writer connection. Use `assign_new_faces` from outside."""
    return [_assign_one(conn, face, params, now) for face in face_ids]


def assign_new_faces(
    writer: Writer,
    face_ids: list[FaceId],
    params: AssignParams,
    *,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> list[Assignment]:
    """The public entry (spec 03, section Interfaces): one writer job, so one transaction."""
    stamp = utc_text(now())
    return writer.submit(lambda conn: assign_faces(conn, face_ids, params, now=stamp)).result()
