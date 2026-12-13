"""Open the encrypted database (SQLCipher, ADR 0005)."""

import re
from pathlib import Path

import sqlcipher3
import sqlite_vec

from pixelpal.db.sql import load_sql

_HEX_KEY = re.compile(r"[0-9a-fA-F]{64}")


class WrongKeyError(Exception):
    """The key does not open this database."""


class InvalidKeyError(ValueError):
    """The key is not 64 hex characters."""


def open_encrypted(path: Path, key_hex: str) -> sqlcipher3.Connection:
    if not _HEX_KEY.fullmatch(key_hex):
        raise InvalidKeyError("the key must be 64 hex characters")
    conn = sqlcipher3.connect(str(path))
    # The one SQL string built in Python: PRAGMA cannot take bound parameters, so the
    # regex above lets only 64 hex characters reach it (no quote, no injection).
    conn.execute(f"PRAGMA key = \"x'{key_hex}'\"")
    try:
        # A wrong key only fails at the first page read, so read once now.
        conn.execute("select count(*) from sqlite_master").fetchone()
    except sqlcipher3.DatabaseError as error:
        conn.close()
        raise WrongKeyError("the key does not open this database") from error
    conn.executescript(load_sql("internal/open_pragmas.sql"))
    # vec0 tables need the extension on every connection, readers and backups included.
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    return conn
