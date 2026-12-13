import json
from datetime import UTC, datetime

import pytest
import sqlcipher3
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.query.log import log_query, run_timed
from pixelpal.query.runner import run_stages
from pixelpal.query.types import QueryState, Slot, Slots

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
KEY = b"k" * 32


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def logged(conn: sqlcipher3.Connection, text: str = "who was with ravi", key: bytes = KEY) -> int:
    slots = Slots(people=(Slot("person", 3, "ravi", 100.0),), leftover="who was")
    return log_query(conn, NOW, key, text, "who_with", slots, {"slots": 1.5, "plan": 2.5}, 2)


def test_log_row_has_hmac_not_text(conn: sqlcipher3.Connection) -> None:
    logged(conn)
    logged(conn)
    logged(conn, key=b"x" * 32)

    rows = conn.execute("select query_hmac from query_log order by id").fetchall()

    assert len(rows[0][0]) == 64 and rows[0] == rows[1] and rows[0] != rows[2]
    dump = str(conn.execute("select * from query_log").fetchall())
    assert "ravi" not in dump and "who was" not in dump


def test_slot_ids_stored_without_matched_words(conn: sqlcipher3.Connection) -> None:
    logged(conn)

    stored = conn.execute("select slot_ids from query_log").fetchone()[0]

    assert json.loads(stored) == [{"kind": "person", "id": 3}]


def test_stage_timings_and_count_recorded(conn: sqlcipher3.Connection) -> None:
    logged(conn)

    row = conn.execute("select intent, timings_ms, result_count from query_log").fetchone()

    assert row[0] == "who_with" and row[2] == 2
    assert json.loads(row[1]) == {"slots": 1.5, "plan": 2.5}


def test_run_timed_gives_same_state_as_run_stages_and_times_each_stage() -> None:
    def first(state: QueryState) -> dict[str, object]:
        return {"text": "a"}

    def second(state: QueryState) -> dict[str, object]:
        return {"intent": state["text"] + "b"}

    start: QueryState = {"raw": "x"}

    state, timings = run_timed(start, [("one", first), ("two", second)])

    assert state == run_stages(start, [first, second])
    assert list(timings) == ["one", "two"] and all(t >= 0 for t in timings.values())
    assert start == {"raw": "x"}


def test_log_rows_cannot_be_updated_or_deleted(conn: sqlcipher3.Connection) -> None:
    logged(conn)

    with pytest.raises(sqlcipher3.IntegrityError):
        conn.execute("update query_log set intent = 'x'")
    with pytest.raises(sqlcipher3.IntegrityError):
        conn.execute("delete from query_log")
