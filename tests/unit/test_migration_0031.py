"""Migration 0031 leaves only the tables that the file memory uses (spec 16, ticket 16.5)."""

import shutil
from pathlib import Path

import pytest
import sqlcipher3
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR

SCHEMA = SQL_DIR / "schema"
KEPT = {
    "audit_log",
    "corrections",
    "deletions",
    "derivations",
    "facts",
    "files",
    "jobs",
    "lineage",
    "schema_migrations",
}
STAMP = "2026-01-01T00:00:00Z"


def tables(conn: sqlcipher3.Connection) -> set[str]:
    sql = "select name from sqlite_master where type = 'table' and name not like 'sqlite_%'"
    return {row[0] for row in conn.execute(sql).fetchall()}


@pytest.fixture
def old(tmp_path: Path) -> sqlcipher3.Connection:
    """A database as migrations 0001 to 0030 leave it, with foreign keys on."""
    folder = tmp_path / "schema"
    folder.mkdir()
    for path in SCHEMA.glob("*.sql"):
        if int(path.name[:4]) <= 30:
            shutil.copy(path, folder / path.name)
    conn = connect_memory()
    conn.execute("pragma foreign_keys = on")
    migrate(conn, folder)
    return conn


def seed(conn: sqlcipher3.Connection) -> None:
    conn.execute("insert into photos (content_hash, recorded_at) values ('h', ?)", (STAMP,))
    conn.execute("insert into files values ('p', 'h', 1, 1, 'present', ?, ?)", (STAMP, STAMP))
    conn.execute("insert into jobs values ('h', 'parse', 'v1', 'pending', 0, ?)", (STAMP,))
    conn.execute(
        "insert into audit_log (at_utc, event, route, request_hmac, status)"
        " values (?, 'forget', 'forget:x', 'aa', 'ok')",
        (STAMP,),
    )
    conn.execute(
        "insert into corrections (op, payload, created_at) values ('reject_fact', '{}', ?)",
        (STAMP,),
    )
    conn.commit()


def test_migrate_drops_photo_tables_when_0031_applies(old: sqlcipher3.Connection) -> None:
    seed(old)

    migrate(old, SCHEMA)

    assert tables(old) == KEPT
    assert old.execute("pragma foreign_key_check").fetchall() == []


def test_forget_audit_survives_when_photo_tables_dropped(old: sqlcipher3.Connection) -> None:
    seed(old)

    migrate(old, SCHEMA)

    assert old.execute("select event, route from audit_log").fetchall() == [("forget", "forget:x")]
    assert old.execute("select op from corrections").fetchall() == [("reject_fact",)]
    assert old.execute("select path from files").fetchall() == [("p",)]
    assert old.execute("select stage from jobs").fetchall() == [("parse",)]
    with pytest.raises(sqlcipher3.Error, match="append-only"):
        old.execute("delete from corrections")


def test_tombstone_accepts_a_file_when_0031_ran(old: sqlcipher3.Connection) -> None:
    migrate(old, SCHEMA)

    old.execute("insert into deletions (kind, key_hmac, deleted_at_utc) values ('file', 'a', 'x')")
