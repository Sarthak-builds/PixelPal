"""Migrations 0020 (corrections) and 0021 (review_items) rebuild a table: rows and ids must stay."""

import shutil
from pathlib import Path

import pytest
import sqlcipher3

from pixelpal.db.connection import open_encrypted
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR

SCHEMA = SQL_DIR / "schema"


def schema_up_to(target: Path, last: int) -> Path:
    target.mkdir(parents=True, exist_ok=True)
    for path in SCHEMA.glob("*.sql"):
        if int(path.name[:4]) <= last:
            shutil.copy(path, target / path.name)
    return target


def rebuilt(conn: sqlcipher3.Connection) -> Path:
    """The schema up to 0021, in a folder beside the database."""
    database = Path(conn.execute("pragma database_list").fetchone()[2])
    return schema_up_to(database.parent / "rebuilt", 21)


def sequence(conn: sqlcipher3.Connection, table: str) -> int:
    row = conn.execute("select seq from sqlite_sequence where name = ?", (table,)).fetchone()
    return int(row[0]) if row else 0


@pytest.fixture
def old_conn(tmp_path: Path) -> sqlcipher3.Connection:
    conn = open_encrypted(tmp_path / "old.db", "ab" * 32)  # the vec0 module is loaded there
    migrate(conn, schema_up_to(tmp_path / "old", 19))
    return conn


def test_corrections_keep_rows_and_ids_when_migration_0020_runs(
    old_conn: sqlcipher3.Connection,
) -> None:
    old_conn.executemany(
        "insert into corrections (op, content_hash, face_index, payload, created_at)"
        " values (?, ?, ?, '{}', '2026-01-01T00:00:00Z')",
        [("rename", None, None), ("assign", "h1", 0), ("not_this_person", "h2", 1)],
    )
    old_conn.commit()
    before = old_conn.execute("select * from corrections order by id").fetchall()

    migrate(old_conn, rebuilt(old_conn))

    assert old_conn.execute("select * from corrections order by id").fetchall() == before


def test_corrections_next_id_is_new_when_migration_0020_runs(
    old_conn: sqlcipher3.Connection,
) -> None:
    old_conn.execute(
        "insert into corrections (op, payload, created_at)"
        " values ('rename', '{}', '2026-01-01T00:00:00Z')"
    )
    old_conn.commit()
    old_max = old_conn.execute("select max(id) from corrections").fetchone()[0]

    migrate(old_conn, rebuilt(old_conn))
    cursor = old_conn.execute(
        "insert into corrections (op, payload, created_at)"
        " values ('rename', '{}', '2026-01-02T00:00:00Z')"
    )

    assert sequence(old_conn, "corrections") >= old_max
    assert cursor.lastrowid > old_max


@pytest.mark.parametrize(
    "statement", ["update corrections set op = 'x'", "delete from corrections"]
)
def test_corrections_stay_append_only_when_migration_0020_ran(
    old_conn: sqlcipher3.Connection, statement: str
) -> None:
    old_conn.execute(
        "insert into corrections (op, payload, created_at)"
        " values ('rename', '{}', '2026-01-01T00:00:00Z')"
    )
    old_conn.commit()
    migrate(old_conn, rebuilt(old_conn))

    with pytest.raises(sqlcipher3.Error, match="append-only"):
        old_conn.execute(statement)


def add_review_items(conn: sqlcipher3.Connection) -> None:
    conn.executemany(
        "insert into review_items (kind, dedupe_key, payload, created_at)"
        " values (?, ?, '{}', '2026-01-01T00:00:00Z')",
        [("merge", "a"), ("self", "b"), ("low_margin", "c")],
    )
    # No code deletes review items, so the old sequence equals the max id. (A row deleted by hand
    # would lose its sequence number in the rebuild; no migration can restore that.)
    conn.commit()


def test_review_items_keep_rows_and_ids_when_migration_0021_runs(
    old_conn: sqlcipher3.Connection,
) -> None:
    add_review_items(old_conn)
    before = old_conn.execute("select * from review_items order by id").fetchall()

    migrate(old_conn, rebuilt(old_conn))

    assert old_conn.execute("select * from review_items order by id").fetchall() == before


def test_review_items_next_id_is_new_when_migration_0021_runs(
    old_conn: sqlcipher3.Connection,
) -> None:
    add_review_items(old_conn)
    old_seq = old_conn.execute("select max(id) from review_items").fetchone()[0]

    migrate(old_conn, rebuilt(old_conn))
    cursor = old_conn.execute(
        "insert into review_items (kind, dedupe_key, payload, created_at)"
        " values ('home', 'd', '{}', '2026-01-02T00:00:00Z')"
    )

    assert sequence(old_conn, "review_items") >= old_seq
    assert cursor.lastrowid > old_seq


def test_review_items_keep_unique_kind_and_key_when_migration_0021_ran(
    old_conn: sqlcipher3.Connection,
) -> None:
    add_review_items(old_conn)
    migrate(old_conn, rebuilt(old_conn))

    with pytest.raises(sqlcipher3.IntegrityError):
        old_conn.execute(
            "insert into review_items (kind, dedupe_key, payload, created_at)"
            " values ('merge', 'a', '{}', '2026-01-03T00:00:00Z')"
        )
