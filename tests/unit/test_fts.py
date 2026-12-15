import shutil
from pathlib import Path

import sqlcipher3
import sqlite_vec

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR


def connect_memory() -> sqlcipher3.Connection:
    connection = sqlcipher3.connect(":memory:")
    connection.enable_load_extension(True)
    sqlite_vec.load(connection)
    connection.enable_load_extension(False)
    return connection


def test_migrate_accepts_gap_when_0004_is_missing(tmp_path: Path) -> None:
    schema = tmp_path / "schema"
    shutil.copytree(SQL_DIR / "schema", schema)
    next(schema.glob("0004_*.sql")).unlink()

    applied = migrate(connect_memory(), schema)

    assert 4 not in applied
    # The gap is the point; later migrations may be added without touching this test.
    assert applied[:4] == [1, 2, 3, 5]
