import json
from datetime import UTC, datetime, timedelta

import pytest
import sqlcipher3
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.query.sessions import inherited_intent, purge_sessions, record_session
from pixelpal.query.types import Slot, Slots

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)


def a_person(name: str = "ravi") -> Slot:
    return Slot(kind="person", id=1, text=name, score=95.0)


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def test_intent_inherited_when_slot_only_and_under_30_minutes(
    conn: sqlcipher3.Connection,
) -> None:
    record_session(conn, NOW - timedelta(minutes=10), "who_with", Slots(), ["p1"])

    intent = inherited_intent(
        conn, NOW, has_intent=False, slots=Slots(people=(a_person(),)), new=False
    )

    assert intent == "who_with"


def test_not_inherited_when_older_than_30_minutes(conn: sqlcipher3.Connection) -> None:
    record_session(conn, NOW - timedelta(minutes=31), "who_with", Slots(), ["p1"])

    intent = inherited_intent(
        conn, NOW, has_intent=False, slots=Slots(people=(a_person(),)), new=False
    )

    assert intent is None


def test_not_inherited_when_new_flag(conn: sqlcipher3.Connection) -> None:
    record_session(conn, NOW - timedelta(minutes=10), "who_with", Slots(), ["p1"])

    intent = inherited_intent(
        conn, NOW, has_intent=False, slots=Slots(people=(a_person(),)), new=True
    )

    assert intent is None


def test_not_inherited_when_query_has_its_own_intent(conn: sqlcipher3.Connection) -> None:
    record_session(conn, NOW - timedelta(minutes=10), "who_with", Slots(), ["p1"])

    intent = inherited_intent(
        conn, NOW, has_intent=True, slots=Slots(people=(a_person(),)), new=False
    )

    assert intent is None


def test_not_inherited_when_previous_intent_out_of_scope(conn: sqlcipher3.Connection) -> None:
    record_session(conn, NOW - timedelta(minutes=10), "out_of_scope", Slots(), ["p1"])

    intent = inherited_intent(
        conn, NOW, has_intent=False, slots=Slots(people=(a_person(),)), new=False
    )

    assert intent is None


def test_rows_older_than_7_days_purged(conn: sqlcipher3.Connection) -> None:
    old = NOW - timedelta(days=7, minutes=1)
    record_session(conn, old, "who_with", Slots(people=(a_person(),)), ["p1"])

    # record_session purges after the insert, so a later query clears the stale row.
    record_session(conn, NOW, "find_photos", Slots(), ["p2"])
    assert conn.execute("select intent from sessions order by id").fetchall() == [("find_photos",)]

    # purge_sessions returns the number of rows it removed.
    record_session(conn, old, "who_with", Slots(people=(a_person(),)), ["p3"])
    assert purge_sessions(conn, NOW) == 1
    assert conn.execute("select count(*) from sessions").fetchone() == (1,)


def test_session_row_holds_ids_not_words(conn: sqlcipher3.Connection) -> None:
    slots = Slots(
        people=(a_person("ravi"),),
        places=(Slot(kind="place", id=2, text="Goa", score=90.0),),
        document_types=(Slot(kind="document_type", id="passport", text="passport", score=100.0),),
    )

    record_session(conn, NOW, "who_with", slots, ["photo-1"])
    row = conn.execute("select slots, result_ids from sessions").fetchone()

    assert row is not None
    stored_slots, stored_results = row
    assert json.loads(stored_slots) == [
        {"kind": "person", "id": 1},
        {"kind": "place", "id": 2},
        {"kind": "document_type", "id": "passport"},
    ]
    assert "ravi" not in stored_slots
    assert "Goa" not in stored_slots
    assert json.loads(stored_results) == ["photo-1"]


def test_migration_creates_sessions_table_on_fresh_db() -> None:
    connection = connect_memory()

    applied = migrate(connection, SQL_DIR / "schema")

    assert 26 in applied
    assert connection.execute("select count(*) from sessions").fetchone() == (0,)
