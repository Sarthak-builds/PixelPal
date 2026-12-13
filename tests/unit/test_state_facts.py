from datetime import UTC, datetime

import pytest
import sqlcipher3
from tests.unit.test_fts import connect_memory

from pixelpal.config import Settings
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.corrections import apply_correction_conn, replay_conn
from pixelpal.memory.facts import current_facts
from pixelpal.memory.people import InputError, check_state_fact
from pixelpal.times import utc_text

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
STAMP = utc_text(NOW)
RELATIONS = Settings().state_relations


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    connection.execute(
        "insert into persons (visible, origin, recorded_at) values (1, 'user', ?)", (STAMP,)
    )
    return connection


def state(conn: sqlcipher3.Connection, **changes: object) -> int:
    args: dict[str, object] = {
        "predicate": "relation_to_self",
        "person_id": 1,
        "relation": "mother",
        "valid_from": STAMP,
    } | changes
    payload = check_state_fact(conn, args, RELATIONS)
    return apply_correction_conn(conn, "state_fact", now=STAMP, **payload)


def add_place(conn: sqlcipher3.Connection) -> int:
    cursor = conn.execute(
        "insert into places (kind, name, trust_tier, created_at_utc)"
        " values ('area', 'Home', 'user', ?)",
        (STAMP,),
    )
    return int(cursor.lastrowid)


def test_state_writes_user_fact_when_object_in_list(conn: sqlcipher3.Connection) -> None:
    state(conn)

    [fact] = current_facts(conn, at=NOW)
    assert (fact.subject, fact.predicate, fact.object) == (
        "person:1",
        "relation_to_self",
        "relation:mother",
    )
    assert (fact.trust_tier, fact.confidence, fact.support_count) == ("user", 1.0, 1)


def test_state_refused_when_object_unknown(conn: sqlcipher3.Connection) -> None:
    with pytest.raises(InputError, match="not a relation"):
        state(conn, relation="nemesis")

    assert conn.execute("select count(*) from corrections").fetchone()[0] == 0


def test_state_fact_survives_rebuild(conn: sqlcipher3.Connection) -> None:
    state(conn)
    conn.execute("delete from facts")

    replay_conn(conn, now=STAMP)

    assert len(current_facts(conn, at=NOW)) == 1


def test_lives_in_object_is_place(conn: sqlcipher3.Connection) -> None:
    place_id = add_place(conn)

    state(conn, predicate="lives_in", relation=str(place_id))

    [fact] = current_facts(conn, at=NOW)
    assert (fact.subject, fact.predicate, fact.object) == (
        "person:1",
        "lives_in",
        f"place:{place_id}",
    )
    assert (fact.trust_tier, fact.confidence, fact.support_count) == ("user", 1.0, 1)


def test_lives_in_refused_when_place_unknown(conn: sqlcipher3.Connection) -> None:
    with pytest.raises(InputError, match="place 99 does not exist"):
        state(conn, predicate="lives_in", relation="99")

    assert conn.execute("select count(*) from corrections").fetchone()[0] == 0
