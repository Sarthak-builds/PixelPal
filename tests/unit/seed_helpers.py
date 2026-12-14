"""Seed helpers shared by query tests: the owner row (`add_self`) and a fixed timestamp."""

import sqlcipher3

STAMP = "2026-12-13T12:00:00Z"


def add_self(conn: sqlcipher3.Connection, person_id: int = 1) -> None:
    conn.execute(
        "insert into persons (id, origin, is_self, recorded_at) values (?, 'user', 1, ?)",
        (person_id, STAMP),
    )
