"""Tombstones of hard forgets (ADR 0013). A row is a keyed HMAC, never the value it blocks.

They sit in `db/` because ingest must read them (`ingest → db`) and `memory/` writes them.
"""

import hmac
from datetime import datetime
from hashlib import sha256

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.times import utc_text


def tombstone_hmac(key: bytes, kind: str, value: str) -> str:
    """Keyed HMAC of what a tombstone blocks. Without the key the value cannot be tested."""
    return hmac.new(key, f"{kind}|{value}".encode(), sha256).hexdigest()


def add_tombstone(
    conn: sqlcipher3.Connection, kind: str, value: str, key: bytes, now: datetime
) -> None:
    row = (kind, tombstone_hmac(key, kind, value), utc_text(now))
    conn.execute(load_sql("internal/insert_tombstone.sql"), row)


def is_forgotten(conn: sqlcipher3.Connection, kind: str, value: str, key: bytes) -> bool:
    row = (kind, tombstone_hmac(key, kind, value))
    return conn.execute(load_sql("internal/select_tombstone.sql"), row).fetchone() is not None


def has_tombstones(conn: sqlcipher3.Connection) -> bool:
    """False for a DB that never forgot anything: callers can skip reading the HMAC key."""
    return conn.execute(load_sql("internal/select_any_tombstone.sql")).fetchone() is not None
