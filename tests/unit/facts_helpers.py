"""Small seed helpers shared by fact and consolidation tests."""

from datetime import UTC, datetime, timedelta

import sqlcipher3

STAMP = "2026-12-13T12:00:00Z"
DAY0 = datetime(2026, 3, 1, 10, 0, tzinfo=UTC)


def add_self(conn: sqlcipher3.Connection, person_id: int = 1) -> None:
    conn.execute(
        "insert into persons (id, origin, is_self, recorded_at) values (?, 'user', 1, ?)",
        (person_id, STAMP),
    )


def add_episode(
    conn: sqlcipher3.Connection,
    episode_id: int,
    day: int,
    *,
    people: tuple[int, ...] = (),
    place: int | None = None,
) -> str:
    """One episode on `day` days after DAY0, with one photo, the given people and place."""
    start = DAY0 + timedelta(days=day)
    end = start + timedelta(hours=1)
    taken = start.strftime("%Y-%m-%dT%H:%M:%SZ")
    photo = f"photo{episode_id}"
    conn.execute(
        "insert into photos (content_hash, taken_at_utc, recorded_at) values (?, ?, ?)",
        (photo, taken, STAMP),
    )
    conn.execute(
        "insert into episodes (id, start_utc, end_utc, photo_count, created_at_utc)"
        " values (?, ?, ?, 1, ?)",
        (episode_id, taken, end.strftime("%Y-%m-%dT%H:%M:%SZ"), STAMP),
    )
    conn.execute("insert into episode_photos values (?, ?, 0)", (episode_id, photo))
    for person in people:
        conn.execute("insert into episode_people values (?, ?, 1)", (episode_id, person))
    if place is not None:
        conn.execute(
            "insert into photo_places (content_hash, score, place_id) values (?, 0.9, ?)",
            (photo, place),
        )
    return photo
