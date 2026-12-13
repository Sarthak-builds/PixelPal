"""Owner corrections and their replay (ADR 0013; architecture.md section 7.7).

Concept: manual labels survive a re-cluster (Immich `assign_source`). Every correction is one
append-only row in `corrections`, aimed at stable L0 keys (content_hash, face_index). The row is
written first, then its effect runs, both in one writer job. After a full re-derivation,
`replay_corrections` runs the effects again in id order. Each effect is idempotent.

Person ids inside a payload point to persons the owner can see. A derived (model) person with no
face and no owner fact is rebuilt under a new id after a re-cluster; a correction that names it
then has no target and is skipped on replay.
"""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.db.writer import Writer
from pixelpal.memory.faces_assign import (
    DEFAULT_MAX_EXEMPLARS,
    FaceId,
    assign_faces,
    face_key,
    split_key,
)
from pixelpal.times import utc_text

Payload = dict[str, Any]
Effect = Callable[[sqlcipher3.Connection, FaceId | None, Payload, str], None]


def _final_person(conn: sqlcipher3.Connection, person_id: int) -> int | None:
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


def _fx_assign_face(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    person = _final_person(conn, int(payload["person_id"]))
    if face is None or person is None:
        return
    conn.execute(load_sql("internal/delete_face_exemplars.sql"), (face_key(face),))
    conn.execute(load_sql("internal/upsert_user_assignment.sql"), (*face, person, now))
    held = conn.execute(load_sql("internal/count_person_exemplars.sql"), (person,)).fetchone()
    if held[0] < DEFAULT_MAX_EXEMPLARS:
        conn.execute(load_sql("internal/insert_exemplar.sql"), (person, face_key(face), now))


def _fx_merge_person(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """Tombstone the source and move its faces and exemplars to the target. No row is deleted."""
    source, target = int(payload["source"]), _final_person(conn, int(payload["target"]))
    if target is None or _final_person(conn, source) in (None, target):
        return  # target gone, source gone, or already merged: nothing to do
    conn.execute(load_sql("internal/set_person_merged.sql"), (target, source))
    conn.execute(load_sql("internal/move_person_faces.sql"), (target, source))
    conn.execute(load_sql("internal/copy_person_exemplars.sql"), (target, source))
    conn.execute(load_sql("internal/delete_person_exemplars.sql"), (source,))


def _fx_split_person(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """Selected faces go to a new owner-made person. Replay re-creates it under the same id."""
    new_id = int(payload["new_person_id"])
    conn.execute(load_sql("internal/insert_user_person_with_id.sql"), (new_id, now))
    for content_hash, face_index in payload["faces"]:
        target = {"person_id": new_id}
        _fx_assign_face(conn, (str(content_hash), int(face_index)), target, now)


def _fx_not_this_person(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """Cut a face-to-person link. The row itself blocks the pair for the assigner."""
    person = _final_person(conn, int(payload["person_id"]))
    if face is None or person is None:
        return
    conn.execute(load_sql("internal/delete_face_assignment_of_person.sql"), (*face, person))
    conn.execute(load_sql("internal/delete_face_exemplars.sql"), (face_key(face),))


def _fx_rename(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    person = _final_person(conn, int(payload["person_id"]))
    if person is not None:
        conn.execute(load_sql("internal/set_person_name.sql"), (payload["display_name"], person))


def _fx_add_alias(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    person = _final_person(conn, int(payload["person_id"]))
    if person is not None:
        conn.execute(load_sql("internal/insert_person_alias.sql"), (person, payload["alias"], now))


def _fx_confirm_self(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """One person is "me". The last confirmation in id order wins."""
    person = _final_person(conn, int(payload["person_id"]))
    if person is not None:
        conn.execute(load_sql("internal/clear_self.sql"))
        conn.execute(load_sql("internal/set_self.sql"), (person,))


_EFFECTS: dict[str, Effect] = {
    "assign_face": _fx_assign_face,
    "merge_person": _fx_merge_person,
    "split_person": _fx_split_person,
    "not_this_person": _fx_not_this_person,
    "rename": _fx_rename,
    "add_alias": _fx_add_alias,
    "confirm_self": _fx_confirm_self,
}


def _face_target(args: dict[str, Any]) -> FaceId | None:
    """The stable key the row points to. A split points to its first selected face."""
    face = args.get("face") or (args["faces"][0] if args.get("faces") else None)
    return None if face is None else (str(face[0]), int(face[1]))


def _payload(args: dict[str, Any]) -> Payload:
    return {k: v for k, v in args.items() if k != "face"}


def apply_correction_conn(conn: sqlcipher3.Connection, op: str, *, now: str, **args: Any) -> int:
    """Append the correction row, then run its effect. Returns the correction id."""
    if op not in _EFFECTS:
        raise ValueError(f"unknown correction op: {op}")
    face = _face_target(args)
    payload = _payload(args)
    if op == "split_person":  # the id is made before the row, so the row can name it
        new_id = conn.execute(load_sql("internal/insert_user_person.sql"), (now,)).lastrowid
        payload["new_person_id"] = new_id
    cursor = conn.execute(
        load_sql("internal/insert_correction.sql"),
        (op, *(face or (None, None)), json.dumps(payload, sort_keys=True), now),
    )
    correction_id = cursor.lastrowid
    assert correction_id is not None
    _EFFECTS[op](conn, face, payload, now)
    return correction_id


def replay_conn(conn: sqlcipher3.Connection, *, since: int = 0, now: str) -> int:
    """Run the effects of rows with id > since, in id order. Appends nothing. Returns the count."""
    rows = conn.execute(load_sql("internal/select_corrections_since.sql"), (since,)).fetchall()
    for _id, op, content_hash, face_index, payload in rows:
        face = None if content_hash is None else (content_hash, int(face_index))
        _EFFECTS[op](conn, face, json.loads(payload), now)
    return len(rows)


def recluster_conn(
    conn: sqlcipher3.Connection,
    *,
    model_id: str,
    max_dist: float,
    now: str,
    min_faces: int = 3,
    margin_min: float = 0.05,
) -> None:
    """Forced full re-cluster: drop model rows only, assign again, replay corrections.

    The new `model_id` is stamped on the clustered faces: it names the state just derived.
    """
    conn.execute(load_sql("internal/delete_model_assignments.sql"))
    conn.execute(load_sql("internal/delete_orphan_exemplars.sql"))
    conn.execute(load_sql("internal/delete_empty_model_persons.sql"))
    conn.execute(load_sql("internal/set_faces_model_id.sql"), (model_id,))
    keys = conn.execute(load_sql("internal/select_clustered_face_keys.sql")).fetchall()
    faces = [split_key(r[0]) for r in keys]
    assign_faces(
        conn, faces, max_dist=max_dist, now=now, min_faces=min_faces, margin_min=margin_min
    )
    replay_conn(conn, now=now)


def apply_correction(
    writer: Writer,
    op: str,
    *,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    **args: Any,
) -> int:
    """The public entry (spec 03, section Interfaces): one writer job, so one transaction."""
    stamp = utc_text(now())
    return writer.submit(lambda conn: apply_correction_conn(conn, op, now=stamp, **args)).result()


def replay_corrections(
    writer: Writer,
    since: int = 0,
    *,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    stamp = utc_text(now())
    return writer.submit(lambda conn: replay_conn(conn, since=since, now=stamp)).result()
