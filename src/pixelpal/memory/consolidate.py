"""The consolidation pass for people (ADR 0011; architecture.md section 7.5).

Order: assign deferred and new faces, refresh exemplars, re-segment episodes (they read the new
assignments), rebuild place rows (they read the episodes), propose home, group trips (they read
episodes and the confirmed home), propose merges, queue low-margin faces, propose "self". Every step
is idempotent: a second run on the same data adds nothing. The pass never merges persons and never
confirms "self": it only writes `review_items` for the owner.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

import numpy as np
import sqlcipher3
from numpy.typing import NDArray

from pixelpal.db.sql import load_sql
from pixelpal.db.writer import Writer
from pixelpal.memory.episodes import SegmenterConfig
from pixelpal.memory.episodes_persist import resegment
from pixelpal.memory.faces_assign import AssignParams, FaceId, assign_faces
from pixelpal.memory.home import HomeConfig
from pixelpal.memory.home_persist import queue_home
from pixelpal.memory.places_rows import rebuild_places
from pixelpal.memory.trips import TripConfig
from pixelpal.memory.trips_persist import regroup_trips
from pixelpal.times import utc_text

Vector = NDArray[np.float32]


@dataclass(frozen=True)
class ConsolidateParams:
    assign: AssignParams
    merge_dist: float  # merge proposal: cosine distance, 1 - faces_merge_cosine_min
    segment: SegmenterConfig = field(default_factory=SegmenterConfig)
    home: HomeConfig = field(default_factory=HomeConfig)
    trip: TripConfig = field(default_factory=TripConfig)


@dataclass(frozen=True)
class ConsolidateReport:
    assigned: int = 0
    deferred: int = 0
    merges_proposed: int = 0
    low_margin_queued: int = 0
    self_proposed: int = 0
    episodes: int = 0
    home_proposed: int = 0
    trips: int = 0
    places: int = 0


def farthest_point_indexes(vectors: list[Vector], limit: int) -> list[int]:
    """Pick up to `limit` indexes so each new pick is the farthest (cosine) from those picked.

    Start at index 0 (inputs come in a fixed order), so the result is deterministic.
    """
    if len(vectors) <= limit:
        return list(range(len(vectors)))
    matrix = np.stack(vectors)
    picked = [0]
    nearest = 1.0 - matrix @ matrix[0]  # distance of every vector to the picked set
    while len(picked) < limit:
        nxt = int(np.argmax(nearest))
        picked.append(nxt)
        nearest = np.minimum(nearest, 1.0 - matrix @ matrix[nxt])
    return picked


def _person_faces(conn: sqlcipher3.Connection, person_id: int) -> tuple[list[str], list[Vector]]:
    rows = conn.execute(load_sql("internal/select_person_face_vectors.sql"), (person_id,))
    keys, vectors = [], []
    for key, blob in rows.fetchall():
        keys.append(key)
        vectors.append(np.frombuffer(blob, dtype=np.float32))
    return keys, vectors


def _refresh_person(
    conn: sqlcipher3.Connection, person_id: int, params: ConsolidateParams, now: str
) -> None:
    keys, vectors = _person_faces(conn, person_id)
    chosen = {keys[i] for i in farthest_point_indexes(vectors, params.assign.max_exemplars)}
    held = {
        r[0]
        for r in conn.execute(
            load_sql("internal/select_person_exemplar_keys.sql"), (person_id,)
        ).fetchall()
    }
    for key in held - chosen:
        conn.execute(load_sql("internal/delete_person_exemplar.sql"), (person_id, key))
    for key in sorted(chosen - held):
        conn.execute(load_sql("internal/insert_exemplar.sql"), (person_id, key, now))


def refresh_exemplars(conn: sqlcipher3.Connection, params: ConsolidateParams, now: str) -> None:
    for person_id, _ in conn.execute(
        load_sql("internal/select_active_persons.sql"), (0,)
    ).fetchall():
        _refresh_person(conn, person_id, params, now)


def _queue(
    conn: sqlcipher3.Connection, kind: str, key: str, payload: dict[str, object], now: str
) -> int:
    """Queue one item. Returns 1 when it is new, 0 when the same item exists already."""
    cursor = conn.execute(
        load_sql("internal/insert_review_item.sql"), (kind, key, json.dumps(payload), now)
    )
    return int(cursor.rowcount)


def _exemplar_vectors(conn: sqlcipher3.Connection, person_id: int) -> NDArray[np.float32]:
    rows = conn.execute(load_sql("internal/select_exemplar_vectors.sql"), (person_id,)).fetchall()
    return np.stack([np.frombuffer(r[0], dtype=np.float32) for r in rows])


def propose_merges(conn: sqlcipher3.Connection, params: ConsolidateParams, now: str) -> int:
    """Queue a `merge` item for each pair of visible persons with close exemplar sets."""
    rows = conn.execute(load_sql("internal/select_active_persons.sql"), (1,)).fetchall()
    exemplars = {r[0]: _exemplar_vectors(conn, r[0]) for r in rows}
    ids = sorted(pid for pid, vectors in exemplars.items() if len(vectors))
    queued = 0
    for n, first in enumerate(ids):
        for second in ids[n + 1 :]:
            distance = 1.0 - float((exemplars[first] @ exemplars[second].T).max())
            if distance <= params.merge_dist:
                payload: dict[str, object] = {"person_a": first, "person_b": second}
                queued += _queue(conn, "merge", f"{first}:{second}", payload, now)
    return queued


def queue_low_margin(conn: sqlcipher3.Connection, now: str) -> int:
    queued = 0
    for content_hash, index, person_id, conf in conn.execute(
        load_sql("internal/select_low_margin_assignments.sql")
    ).fetchall():
        payload: dict[str, object] = {
            "content_hash": content_hash,
            "face_index": index,
            "person_id": person_id,
            "margin": conf,
        }
        queued += _queue(conn, "low_margin", f"{content_hash}:{index}", payload, now)
    return queued


def propose_self(conn: sqlcipher3.Connection, now: str) -> int:
    """The visible person with the most faces, unless the owner confirmed "self" already."""
    if conn.execute(load_sql("internal/count_confirm_self.sql")).fetchone()[0]:
        return 0
    rows = conn.execute(load_sql("internal/select_active_persons.sql"), (1,)).fetchall()
    if not rows:
        return 0
    person_id, faces = max(rows, key=lambda r: (r[1], -r[0]))
    return _queue(conn, "self", "self", {"person_id": person_id, "faces": faces}, now)


def _deferred_faces(conn: sqlcipher3.Connection) -> list[FaceId]:
    rows = conn.execute(load_sql("internal/select_unassigned_clustered_faces.sql")).fetchall()
    return [(r[0], int(r[1])) for r in rows]


def consolidate_connection(
    conn: sqlcipher3.Connection, params: ConsolidateParams, now: str
) -> ConsolidateReport:
    """Run the whole pass on the writer connection. Use `consolidate` from outside."""
    results = assign_faces(conn, _deferred_faces(conn), params.assign, now=now)
    refresh_exemplars(conn, params, now)
    episodes = resegment(conn, params.segment, now)
    places = rebuild_places(conn, now)  # reads the new episodes
    home_proposed = queue_home(conn, params.home, now)
    trips = regroup_trips(conn, params.trip, now)  # after episodes and home
    merges_proposed = propose_merges(conn, params, now)
    low_margin_queued = queue_low_margin(conn, now)
    self_proposed = propose_self(conn, now)
    return ConsolidateReport(
        assigned=sum(r.outcome in ("joined", "created") for r in results),
        deferred=sum(r.outcome == "deferred" for r in results),
        merges_proposed=merges_proposed,
        low_margin_queued=low_margin_queued,
        self_proposed=self_proposed,
        episodes=episodes,
        home_proposed=home_proposed,
        trips=trips,
        places=places,
    )


def tables_exist(conn: sqlcipher3.Connection) -> bool:
    sql = load_sql("internal/select_table_exists.sql")
    return all(conn.execute(sql, (t,)).fetchone()[0] for t in ("faces", "persons", "review_items"))


def consolidate(
    writer: Writer,
    params: ConsolidateParams,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> ConsolidateReport:
    """The public entry: one writer job, so one transaction."""
    stamp = utc_text(now())
    return writer.submit(lambda conn: consolidate_connection(conn, params, stamp)).result()
