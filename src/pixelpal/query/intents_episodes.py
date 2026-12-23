"""Intent runners: who_with, last_seen_person, count_events, where_was_i, timeline (spec 07)."""

from collections.abc import Callable
from datetime import datetime
from typing import Any

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.query.types import PlanResult, Slots
from pixelpal.times import utc_text

Runner = Callable[[sqlcipher3.Connection, Slots], PlanResult]


def _params(slots: Slots) -> dict[str, Any]:
    """Named SQL parameters from the slots. A missing slot is null, which means no filter."""
    time = slots.time
    return {
        "person_id": slots.people[0].id if slots.people else None,
        "place_id": slots.places[0].id if slots.places else None,
        "start": utc_text(time.start) if time else None,
        "end": utc_text(time.end) if time else None,
    }


def _rows(conn: sqlcipher3.Connection, name: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    sql = load_sql("queries/_matched_episodes.sql") + load_sql(f"queries/{name}.sql")
    cursor = conn.execute(sql, params)
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def _episode_ids(conn: sqlcipher3.Connection, params: dict[str, Any]) -> tuple[int, ...]:
    return tuple(row["episode_id"] for row in _rows(conn, "episode_ids", params))


def _first_photos(
    conn: sqlcipher3.Connection, params: dict[str, Any], episode_ids: tuple[int, ...]
) -> tuple[str, ...]:
    wanted = set(episode_ids)
    rows = _rows(conn, "episode_first_photos", params)
    return tuple(row["content_hash"] for row in rows if row["episode_id"] in wanted)


def run_who_with(conn: sqlcipher3.Connection, slots: Slots) -> PlanResult:
    params = _params(slots)
    return PlanResult(rows=_rows(conn, "who_with", params), episode_ids=_episode_ids(conn, params))


def _photos_in_range(
    conn: sqlcipher3.Connection, start: datetime | str | None, end: datetime | str | None
) -> int:
    row = conn.execute(
        load_sql("internal/count_photos_between.sql"), {"start": start, "end": end}
    ).fetchone()
    return int(row[0]) if row else 0


def run_count_events(conn: sqlcipher3.Connection, slots: Slots) -> PlanResult:
    """An unknown name always declines, even when another name resolved and the count is above
    zero. Otherwise a zero is no photos in range (decline) or a true zero (no event matches)."""
    if slots.unresolved:
        return PlanResult(decline="unknown_entity")
    params = _params(slots)
    rows = _rows(conn, "count_events", params)
    if rows and rows[0]["count"] > 0:
        return PlanResult(rows=rows, episode_ids=_episode_ids(conn, params))
    if slots.time is not None and _photos_in_range(conn, params["start"], params["end"]) == 0:
        return PlanResult(decline="no_coverage")
    return PlanResult(rows=rows)


def run_count_photos(conn: sqlcipher3.Connection, slots: Slots) -> PlanResult:
    """Count photos. A place filter has no photo-level link yet, so it gives no answer."""
    if slots.unresolved:
        return PlanResult(decline="unknown_entity")
    if slots.places:
        return PlanResult()
    row = conn.execute(load_sql("queries/count_photos.sql"), _params(slots)).fetchone()
    count = int(row[0]) if row else 0
    return PlanResult(rows=[{"count": count}])


def run_where_was_i(conn: sqlcipher3.Connection, slots: Slots) -> PlanResult:
    params = _params(slots)
    return PlanResult(
        rows=_rows(conn, "where_was_i", params), episode_ids=_episode_ids(conn, params)
    )


def run_last_seen_person(conn: sqlcipher3.Connection, slots: Slots) -> PlanResult:
    params = _params(slots)
    if params["person_id"] is None:
        return PlanResult()
    rows = _rows(conn, "last_seen_person", params)
    ids = tuple(row["episode_id"] for row in rows)
    return PlanResult(rows=rows, episode_ids=ids, photo_ids=_first_photos(conn, params, ids))


def run_timeline(conn: sqlcipher3.Connection, slots: Slots) -> PlanResult:
    params = _params(slots)
    rows = _rows(conn, "timeline", params)
    ids = tuple(row["episode_id"] for row in rows)
    return PlanResult(rows=rows, episode_ids=ids, photo_ids=_first_photos(conn, params, ids))


RUNNERS: dict[str, Runner] = {
    "who_with": run_who_with,
    "last_seen_person": run_last_seen_person,
    "count_events": run_count_events,
    "count_photos": run_count_photos,
    "where_was_i": run_where_was_i,
    "timeline": run_timeline,
}
"""Run the fixed SQL of one intent (ADR 0014). One versioned SQL file per intent in `sql/queries/`.

Each intent module fills its own `RUNNERS` dict, so tickets never edit the same lines here.
A runner takes the connection and the slots and returns a `PlanResult`.
"""
