"""Spike S1: SQLCipher + sqlite-vec on Windows. Throwaway; never imported by src/."""
import re
import sqlite3
from pathlib import Path

import sqlcipher3
import sqlite_vec

CANARY = b"CANARY-PIXELPAL-7f3a"
_HEX_KEY = re.compile(r"[0-9a-fA-F]{64}")


def _load_vec(conn: sqlite3.Connection | sqlcipher3.Connection) -> None:
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)


def open_cipher(path: Path, key_hex: str) -> sqlcipher3.Connection:
    # PRAGMA cannot take bound parameters. A validated 64-char hex key is the
    # only text we put in the statement, so no quote or escape can get through.
    if not _HEX_KEY.fullmatch(key_hex):
        raise ValueError("key must be 64 hex characters")
    conn = sqlcipher3.connect(str(path))
    conn.execute(f"PRAGMA key = \"x'{key_hex}'\"")
    # A wrong key only fails on the first page read, so read once now.
    conn.execute("select count(*) from sqlite_master").fetchone()
    _load_vec(conn)
    return conn


def open_plain(path: Path) -> sqlite3.Connection:
    """Option C base: stdlib sqlite with sqlite-vec and no encryption."""
    conn = sqlite3.connect(str(path))
    _load_vec(conn)
    return conn


def scan_for_bytes(path: Path, needle: bytes) -> list[str]:
    """Return which SQLite files (db, -wal, -shm) contain the raw bytes."""
    found = []
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(path) + suffix)
        if candidate.exists() and needle in candidate.read_bytes():
            found.append(suffix or "db")
    return found
