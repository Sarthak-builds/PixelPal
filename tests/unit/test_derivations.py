from datetime import UTC, datetime

import pytest
import sqlcipher3
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.derivations import add_lineage, record_derivation

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def test_derivation_row_written_when_step_runs(conn: sqlcipher3.Connection) -> None:
    derivation_id = record_derivation(conn, "episodes", "1", {"gap_minutes": 90}, "hash-a", now=NOW)

    row = conn.execute(
        "select process, version, params, input_hash, recorded_at_utc from derivations"
    ).fetchone()
    assert derivation_id is not None
    assert row == ("episodes", "1", '{"gap_minutes": 90}', "hash-a", "2026-12-13T12:00:00Z")


def test_no_rows_written_when_input_hash_same(conn: sqlcipher3.Connection) -> None:
    record_derivation(conn, "episodes", "1", {}, "hash-a", now=NOW)

    again = record_derivation(conn, "episodes", "1", {}, "hash-a", now=NOW)
    new_hash = record_derivation(conn, "episodes", "1", {}, "hash-b", now=NOW)

    assert again is None
    assert new_hash is not None
    assert conn.execute("select count(*) from derivations").fetchone() == (2,)


def test_lineage_links_output_to_inputs(conn: sqlcipher3.Connection) -> None:
    derivation_id = record_derivation(conn, "episodes", "1", {}, "hash-a", now=NOW)
    assert derivation_id is not None

    add_lineage(conn, derivation_id, ("episode", "7"), [("photo", "h1"), ("photo", "h2")])

    rows = conn.execute(
        "select output_kind, output_id, input_kind, input_id, derivation_id"
        " from lineage order by input_id"
    ).fetchall()
    assert rows == [
        ("episode", "7", "photo", "h1", derivation_id),
        ("episode", "7", "photo", "h2", derivation_id),
    ]
