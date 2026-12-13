"""Write episodes to the database (ADR 0011; architecture.md section 7.2).

`resegment` reads the camera photos, runs the pure segmenter, and rewrites `episodes`,
`episode_photos` and `episode_people`. The caller owns the transaction: the writer job commits
all of it or none of it. Logs carry counts only, never a point or a hash.
"""

import json
from collections.abc import Sequence
from datetime import datetime

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.memory.episodes import (
    EpisodeDraft,
    SegmenterConfig,
    SegmentPhoto,
    segment,
    stable_ids,
)
from pixelpal.perception.exif_time import TimeSource
from pixelpal.times import utc_text


def load_segment_photos(conn: sqlcipher3.Connection) -> list[SegmentPhoto]:
    rows = conn.execute(load_sql("internal/select_segment_photos.sql")).fetchall()
    return [
        SegmentPhoto(
            content_hash=content_hash,
            taken_at_utc=datetime.fromisoformat(taken_at),
            lat=lat,
            lon=lon,
            camera=True,  # the query keeps camera photos only
            time_source=_time_source(source),
            place_key=place_key,
            locality_key=locality_key,
        )
        for content_hash, taken_at, lat, lon, source, place_key, locality_key in rows
    ]


def _time_source(value: str) -> TimeSource:
    # The query limits values to the three camera sources, so the cast is safe.
    return value  # type: ignore[return-value]


def _old_sets(conn: sqlcipher3.Connection) -> dict[int, frozenset[str]]:
    sets: dict[int, set[str]] = {}
    for episode_id, content_hash in conn.execute(
        load_sql("internal/select_episode_photos.sql")
    ).fetchall():
        sets.setdefault(episode_id, set()).add(content_hash)
    return {episode_id: frozenset(hashes) for episode_id, hashes in sets.items()}


def _write_episode(
    conn: sqlcipher3.Connection, draft: EpisodeDraft, kept_id: int | None, now: str
) -> int:
    values = (utc_text(draft.start), utc_text(draft.end), len(draft.photo_hashes), now)
    if kept_id is None:
        return int(conn.execute(load_sql("internal/insert_episode.sql"), values).lastrowid or 0)
    conn.execute(load_sql("internal/upsert_episode.sql"), (kept_id, *values))
    return kept_id


def write_episodes(
    conn: sqlcipher3.Connection, drafts: Sequence[EpisodeDraft], now: str
) -> list[int]:
    """Replace all episode rows by `drafts`. An old id stays with a draft that overlaps it."""
    ids = stable_ids(_old_sets(conn), drafts)
    conn.execute(load_sql("internal/delete_episode_people.sql"))
    conn.execute(load_sql("internal/delete_episode_photos.sql"))
    kept = [i for i in ids if i is not None]
    conn.execute(load_sql("internal/delete_episodes_except.sql"), (json.dumps(kept),))
    written: list[int] = []
    for draft, kept_id in zip(drafts, ids, strict=True):
        episode_id = _write_episode(conn, draft, kept_id, now)
        written.append(episode_id)
        for position, content_hash in enumerate(draft.photo_hashes):
            conn.execute(
                load_sql("internal/insert_episode_photo.sql"), (episode_id, content_hash, position)
            )
    conn.execute(load_sql("internal/insert_episode_people.sql"))
    return written


def resegment(conn: sqlcipher3.Connection, config: SegmenterConfig, now: str) -> int:
    """Re-segment all camera photos. Returns the number of episodes."""
    drafts = segment(load_segment_photos(conn), config)
    return len(write_episodes(conn, drafts, now))
