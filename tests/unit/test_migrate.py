from pathlib import Path

import pytest
import sqlcipher3

from pixelpal.db.migrate import MigrationChecksumError, load_migrations, migrate


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    # No key set: an unencrypted in-memory DB is enough to test the runner itself.
    return sqlcipher3.connect(":memory:")


def write_migration(schema_dir: Path, name: str, sql: str) -> None:
    schema_dir.mkdir(parents=True, exist_ok=True)
    (schema_dir / name).write_text(sql, encoding="utf-8")


def test_migrate_applies_in_order_when_db_empty(
    conn: sqlcipher3.Connection, tmp_path: Path
) -> None:
    # 0002 is written first. It inserts into a table that only 0001 creates, so it
    # fails if the runner follows file creation order and not the version number.
    write_migration(tmp_path, "0002_seed.sql", "insert into things(name) values ('x');")
    write_migration(tmp_path, "0001_things.sql", "create table things(name text);")

    applied = migrate(conn, tmp_path)

    assert applied == [1, 2]
    assert conn.execute("select name from things").fetchall() == [("x",)]
    versions = conn.execute("select version from schema_migrations order by rowid").fetchall()
    assert versions == [(1,), (2,)]


def test_migrate_rejects_file_when_checksum_changed(
    conn: sqlcipher3.Connection, tmp_path: Path
) -> None:
    write_migration(tmp_path, "0001_things.sql", "create table things(name text);")
    migrate(conn, tmp_path)
    # The file is edited after it was applied: this must never pass silently.
    write_migration(tmp_path, "0001_things.sql", "create table things(name text, extra text);")

    with pytest.raises(MigrationChecksumError):
        migrate(conn, tmp_path)


def test_migrate_applies_nothing_when_db_is_up_to_date(
    conn: sqlcipher3.Connection, tmp_path: Path
) -> None:
    write_migration(tmp_path, "0001_things.sql", "create table things(name text);")
    migrate(conn, tmp_path)

    assert migrate(conn, tmp_path) == []


def test_migrate_rolls_back_file_when_a_statement_fails(
    conn: sqlcipher3.Connection, tmp_path: Path
) -> None:
    write_migration(tmp_path, "0001_things.sql", "create table things(name text);")
    # 0002 creates a table, then fails on a missing table: nothing of 0002 may stay.
    write_migration(
        tmp_path,
        "0002_broken.sql",
        "create table half_done(x text); insert into missing_table values (1);",
    )

    with pytest.raises(sqlcipher3.Error):
        migrate(conn, tmp_path)

    tables = {row[0] for row in conn.execute("select name from sqlite_master where type = 'table'")}
    assert "half_done" not in tables  # the failed file left nothing behind
    assert conn.execute("select version from schema_migrations").fetchall() == [(1,)]
    conn.execute("select 1")  # and the connection is still usable


def test_load_migrations_rejects_duplicate_versions_when_two_files_share_one(
    tmp_path: Path,
) -> None:
    write_migration(tmp_path, "0001_first.sql", "select 1;")
    write_migration(tmp_path, "0001_second.sql", "select 2;")

    with pytest.raises(ValueError, match="duplicate"):
        load_migrations(tmp_path)
