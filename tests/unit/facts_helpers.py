"""Small seed helpers shared by fact and consolidation tests."""

import sqlcipher3

STAMP = "2026-12-13T12:00:00Z"


def add_self(conn: sqlcipher3.Connection, person_id: int = 1) -> None:
    conn.execute(
        "insert into persons (id, origin, is_self, recorded_at) values (?, 'user', 1, ?)",
        (person_id, STAMP),
    )
