from pathlib import Path

import pytest

from pixelpal.db.connection import InvalidKeyError, WrongKeyError, open_encrypted

KEY = "ab" * 32
WRONG_KEY = "cd" * 32


def test_open_fails_when_key_is_wrong(tmp_path: Path) -> None:
    db = tmp_path / "t.db"
    conn = open_encrypted(db, KEY)
    conn.execute("create table t(x)")
    conn.commit()
    conn.close()

    with pytest.raises(WrongKeyError):
        open_encrypted(db, WRONG_KEY)


def test_open_rejects_key_when_not_64_hex_characters(tmp_path: Path) -> None:
    # PRAGMA cannot take bound parameters, so only a strict hex key may reach it.
    with pytest.raises(InvalidKeyError):
        open_encrypted(tmp_path / "t.db", "it's-a-quote")


def test_open_sets_safety_pragmas_when_key_is_right(tmp_path: Path) -> None:
    conn = open_encrypted(tmp_path / "t.db", KEY)

    assert conn.execute("pragma journal_mode").fetchone() == ("wal",)
    assert conn.execute("pragma foreign_keys").fetchone() == (1,)
    assert conn.execute("pragma secure_delete").fetchone() == (1,)
    conn.close()
