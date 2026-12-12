from contextlib import closing
from pathlib import Path

import pytest
import sqlcipher3
import sqlite_vec
from s1_cipher_vec import CANARY, open_cipher, open_plain, scan_for_bytes

KEY = "ab" * 32
WRONG_KEY = "cd" * 32


def test_cipher_wrong_key_fails_when_key_is_wrong(tmp_path: Path) -> None:
    db = tmp_path / "t.db"
    with closing(open_cipher(db, KEY)) as conn:
        conn.execute("create table t(x)")
        conn.execute("insert into t values (1)")
        conn.commit()

    with pytest.raises(sqlcipher3.DatabaseError):
        open_cipher(db, WRONG_KEY)


def test_cipher_rejects_key_when_not_64_hex_chars(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        open_cipher(tmp_path / "x.db", "it's-a-quote")


def test_vec_knn_returns_nearest_when_loaded_in_cipher_connection(tmp_path: Path) -> None:
    with closing(open_cipher(tmp_path / "v.db", KEY)) as conn:
        conn.execute("create virtual table v using vec0(embedding float[4])")
        vectors = {1: [1, 0, 0, 0], 2: [0, 1, 0, 0], 3: [0, 0, 1, 0]}
        for rowid, vec in vectors.items():
            conn.execute(
                "insert into v(rowid, embedding) values (?, ?)",
                (rowid, sqlite_vec.serialize_float32(vec)),
            )
        query = sqlite_vec.serialize_float32([0.9, 0.1, 0, 0])
        nearest = conn.execute(
            "select rowid from v where embedding match ? and k = 1", (query,)
        ).fetchone()

    # [0.9, 0.1, 0, 0] is closest to [1, 0, 0, 0] (rowid 1): worked by hand.
    assert nearest[0] == 1


def test_canary_absent_from_file_when_cipher_on(tmp_path: Path) -> None:
    db = tmp_path / "c.db"
    with closing(open_cipher(db, KEY)) as conn:
        conn.execute("pragma journal_mode=wal")
        conn.execute("create table t(x text)")
        conn.execute("insert into t values (?)", (CANARY.decode(),))
        conn.commit()

        # Connection stays open, so the new page is still in the -wal file.
        assert scan_for_bytes(db, CANARY) == []
        # After a checkpoint the page moves into the main file: check that too.
        conn.execute("pragma wal_checkpoint(TRUNCATE)")
        assert scan_for_bytes(db, CANARY) == []


def test_canary_present_in_file_when_cipher_off(tmp_path: Path) -> None:
    # Positive control: proves scan_for_bytes can find the canary at all.
    db = tmp_path / "p.db"
    with closing(open_plain(db)) as conn:
        conn.execute("pragma journal_mode=wal")
        conn.execute("create table t(x text)")
        conn.execute("insert into t values (?)", (CANARY.decode(),))
        conn.commit()

        assert scan_for_bytes(db, CANARY) != []


def test_vec_knn_returns_nearest_when_loaded_in_plain_connection(tmp_path: Path) -> None:
    # Option C: same KNN check on stdlib sqlite, so both options report KNN.
    with closing(open_plain(tmp_path / "pv.db")) as conn:
        conn.execute("create virtual table v using vec0(embedding float[4])")
        for rowid, vec in {1: [1, 0, 0, 0], 2: [0, 1, 0, 0]}.items():
            conn.execute(
                "insert into v(rowid, embedding) values (?, ?)",
                (rowid, sqlite_vec.serialize_float32(vec)),
            )
        query = sqlite_vec.serialize_float32([0.9, 0.1, 0, 0])
        nearest = conn.execute(
            "select rowid from v where embedding match ? and k = 1", (query,)
        ).fetchone()
    assert nearest[0] == 1
