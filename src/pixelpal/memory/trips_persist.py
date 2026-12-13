"""Write trips to the database (ADR 0018; architecture.md section 7.2 step 6).

`regroup_trips` reads the episodes with their centroid, reads the confirmed home, runs the pure
`group_trips`, and rewrites `trips` and `trip_episodes`. With no confirmed home it writes none.
The caller owns the transaction. Logs carry counts only, never a point.
"""

import json
from collections.abc import Sequence
from datetime import datetime

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.memory.episodes import EpisodeDraft, stable_ids
from pixelpal.memory.home_persist import confirmed_home
from pixelpal.memory.trips import TripConfig, TripDraft, TripEpisode, group_trips
from pixelpal.times import utc_text


def load_trip_episodes(conn: sqlcipher3.Connection) -> list[TripEpisode]:
    rows = conn.execute(load_sql("internal/select_trip_episodes.sql")).fetchall()
    return [
        TripEpisode(
            episode_id=episode_id,
            start=datetime.fromisoformat(start),
            end=datetime.fromisoformat(end),
            lat=lat,
            lon=lon,
            locality=locality,
        )
        for episode_id, start, end, lat, lon, locality in rows
    ]


def _old_sets(conn: sqlcipher3.Connection) -> dict[int, frozenset[str]]:
    sets: dict[int, set[str]] = {}
    for trip_id, episode_id in conn.execute(load_sql("internal/select_trip_links.sql")).fetchall():
        sets.setdefault(trip_id, set()).add(str(episode_id))
    return {trip_id: frozenset(ids) for trip_id, ids in sets.items()}


def _as_episode_drafts(drafts: Sequence[TripDraft]) -> list[EpisodeDraft]:
    # `stable_ids` matches by set overlap; episode ids stand in for photo hashes (ADR 0011).
    return [
        EpisodeDraft(photo_hashes=tuple(str(i) for i in d.episode_ids), start=d.start, end=d.end)
        for d in drafts
    ]


def _write_trip(
    conn: sqlcipher3.Connection, draft: TripDraft, kept_id: int | None, now: str
) -> int:
    values = (
        utc_text(draft.start),
        utc_text(draft.end),
        len(draft.episode_ids),
        draft.title,
        now,
    )
    if kept_id is None:
        return int(conn.execute(load_sql("internal/insert_trip.sql"), values).lastrowid or 0)
    conn.execute(load_sql("internal/upsert_trip.sql"), (kept_id, *values))
    return kept_id


def write_trips(conn: sqlcipher3.Connection, drafts: Sequence[TripDraft], now: str) -> list[int]:
    """Replace all trip rows by `drafts`. An old id stays with a draft that overlaps it."""
    ids = stable_ids(_old_sets(conn), _as_episode_drafts(drafts))
    conn.execute(load_sql("internal/delete_trip_episodes.sql"))
    kept = [i for i in ids if i is not None]
    conn.execute(load_sql("internal/delete_trips_except.sql"), (json.dumps(kept),))
    written: list[int] = []
    for draft, kept_id in zip(drafts, ids, strict=True):
        trip_id = _write_trip(conn, draft, kept_id, now)
        written.append(trip_id)
        for episode_id in draft.episode_ids:
            conn.execute(load_sql("internal/insert_trip_episode.sql"), (trip_id, episode_id))
    return written


def regroup_trips(conn: sqlcipher3.Connection, config: TripConfig, now: str) -> int:
    """Rebuild all trips. Returns the number of trips. No confirmed home: none, rows cleared."""
    drafts = group_trips(load_trip_episodes(conn), confirmed_home(conn), config)
    return len(write_trips(conn, drafts, now))
