"""Create and rebuild `places` rows from episodes (ADR 0018; spec 05).

A place key is the POI (`poi_key`) or, with no POI, the locality (an area place). An episode takes
the most common POI among its photos, else the most common locality. A row exists after 2 or more
episodes at the key, or when a user row holds the key already. Rows with trust tier `user` are
never changed or dropped. Derived rows are rebuilt under the same id, and one with fewer than 2
episodes and no reference is removed. The caller owns the transaction. Logs carry counts only.
"""

import logging
from collections import Counter, defaultdict
from collections.abc import Sequence

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.memory.places_fuse import should_create_place_row

log = logging.getLogger(__name__)

PlaceKey = tuple[str, str]  # ("poi", poi_key) or ("area", lowercased locality)
Photo = tuple[str | None, str | None]  # poi_key, locality


def _mode(values: Sequence[str]) -> str | None:
    """Most common value; a tie goes to the smallest text, so the result is stable."""
    counts = Counter(values)
    return min(counts, key=lambda v: (-counts[v], v)) if counts else None


def episode_key(photos: Sequence[Photo]) -> PlaceKey | None:
    poi = _mode([p for p, _ in photos if p])
    if poi is not None:
        return ("poi", poi)
    locality = _mode([loc.strip() for p, loc in photos if p is None and loc and loc.strip()])
    return ("area", locality.lower()) if locality is not None else None


def _episode_photos(conn: sqlcipher3.Connection) -> dict[int, list[Photo]]:
    grouped: dict[int, list[Photo]] = defaultdict(list)
    for episode_id, poi, locality in conn.execute(
        load_sql("internal/select_episode_place_inputs.sql")
    ).fetchall():
        grouped[episode_id].append((poi, locality))
    return grouped


def count_episodes(
    grouped: dict[int, list[Photo]],
) -> tuple[Counter[PlaceKey], dict[PlaceKey, str]]:
    """Distinct episodes per key, and the most common locality text seen for each key."""
    counts: Counter[PlaceKey] = Counter()
    localities: dict[PlaceKey, list[str]] = defaultdict(list)
    for photos in grouped.values():
        key = episode_key(photos)
        if key is None:
            continue
        counts[key] += 1
        localities[key] += [loc.strip() for _, loc in photos if loc and loc.strip()]
    return counts, {k: _mode(v) or "" for k, v in localities.items()}


def _existing(conn: sqlcipher3.Connection) -> tuple[dict[PlaceKey, tuple[int, str]], set[int]]:
    """Existing rows by key (id, trust tier), and the ids of all derived rows."""
    by_key: dict[PlaceKey, tuple[int, str]] = {}
    derived: set[int] = set()
    for place_id, kind, poi_key, name, tier in conn.execute(
        load_sql("internal/select_places_for_rebuild.sql")
    ).fetchall():
        key = ("poi", poi_key) if kind == "poi" and poi_key else ("area", str(name).lower())
        by_key.setdefault(key, (place_id, tier))
        if tier != "user":
            derived.add(place_id)
    return by_key, derived


def _poi_fields(conn: sqlcipher3.Connection, poi_key: str) -> tuple[str, str | None]:
    row = conn.execute(load_sql("internal/select_poi_name.sql"), (poi_key,)).fetchone()
    return (row[0], row[1]) if row else (poi_key, None)


def _write_place(
    conn: sqlcipher3.Connection,
    key: PlaceKey,
    locality: str,
    held: tuple[int, str] | None,
    now: str,
) -> int | None:
    """Insert or refresh the derived row of `key`. Returns its id, or None for a user row."""
    kind, value = key
    if kind == "poi":
        name, category = _poi_fields(conn, value)
        fields = (name, category, locality or None)
    else:
        fields = (locality, None, locality)
    if held is None:
        cursor = conn.execute(
            load_sql("internal/insert_derived_place.sql"),
            (kind, value if kind == "poi" else None, *fields, now),
        )
        return int(cursor.lastrowid or 0)
    if held[1] == "user":
        return held[0]
    conn.execute(load_sql("internal/update_derived_place.sql"), (held[0], *fields))
    return held[0]


def _link(conn: sqlcipher3.Connection, key: PlaceKey, place_id: int, locality: str) -> None:
    if key[0] == "poi":
        conn.execute(load_sql("internal/link_poi_photos.sql"), (place_id, key[1]))
    else:
        conn.execute(load_sql("internal/link_area_photos.sql"), (place_id, locality))


def _drop_stale(conn: sqlcipher3.Connection, derived: set[int], kept: set[int]) -> int:
    dropped = 0
    for place_id in sorted(derived - kept):
        if conn.execute(load_sql("internal/count_place_references.sql"), (place_id,)).fetchone()[0]:
            continue  # a correction or the owner points at it
        dropped += conn.execute(load_sql("internal/delete_place.sql"), (place_id,)).rowcount
    return dropped


def rebuild_places(conn: sqlcipher3.Connection, now: str) -> int:
    """Rebuild derived `places` rows from the episodes. Returns the number of rows kept or made."""
    counts, localities = count_episodes(_episode_photos(conn))
    held, derived = _existing(conn)
    conn.execute(load_sql("internal/clear_derived_place_links.sql"))
    kept: set[int] = set()
    for key in sorted(counts):
        user_named = key in held and held[key][1] == "user"
        if not should_create_place_row(counts[key], user_named):
            continue
        place_id = _write_place(conn, key, localities[key], held.get(key), now)
        if place_id is not None:
            kept.add(place_id)
            _link(conn, key, place_id, localities[key])
    dropped = _drop_stale(conn, derived, kept)
    log.debug("places rebuilt", extra={"places": len(kept), "dropped": dropped})
    return len(kept)
