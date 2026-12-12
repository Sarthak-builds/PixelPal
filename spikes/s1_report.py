"""Prints facts for the S1 result table. Throwaway."""
import sqlite3
import tempfile
from collections.abc import Callable
from pathlib import Path

import sqlcipher3
import sqlite_vec
from s1_cipher_vec import CANARY, open_cipher, open_plain, scan_for_bytes

KEY = "ab" * 32


def report(label: str, opener: Callable[[Path], object], is_cipher: bool) -> None:
    with tempfile.TemporaryDirectory() as d:
        db = Path(d) / "r.db"
        conn = opener(db)
        mode = conn.execute("pragma journal_mode=wal").fetchone()[0]
        conn.execute("create table t(x text)")
        conn.execute("insert into t values (?)", (CANARY.decode(),))
        conn.execute("create virtual table v using vec0(e float[4])")
        vec = sqlite_vec.serialize_float32([1, 0, 0, 0])
        conn.execute("insert into v(rowid, e) values (1, ?)", (vec,))
        conn.commit()
        wal = Path(str(db) + "-wal")
        wal_bytes = wal.stat().st_size if wal.exists() else None
        print(label, "journal_mode", mode, "wal_bytes", wal_bytes)
        print(label, "vec_version", conn.execute("select vec_version()").fetchone()[0])
        print(label, "canary_in (before checkpoint)", scan_for_bytes(db, CANARY))
        conn.execute("pragma wal_checkpoint(TRUNCATE)")
        print(label, "canary_in (after checkpoint)", scan_for_bytes(db, CANARY))
        if is_cipher:
            print(label, "cipher_version", conn.execute("pragma cipher_version").fetchone()[0])
        print(label, "sqlite_version", conn.execute("select sqlite_version()").fetchone()[0])
        conn.close()


if __name__ == "__main__":
    report("A", lambda p: open_cipher(p, KEY), is_cipher=True)
    report("C", open_plain, is_cipher=False)
    print("stdlib sqlite", sqlite3.sqlite_version, "| sqlcipher3 sqlite", sqlcipher3.sqlite_version)
