from dataclasses import replace
from datetime import timedelta

import pytest
import sqlcipher3
from tests.unit.test_facts import DAY, NOW, REGISTRY, draft
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.corrections import apply_correction_conn, replay_conn
from pixelpal.memory.facts import current_facts, facts_as_known, upsert_fact
from pixelpal.times import utc_text

STAMP = utc_text(NOW)
TRIPLE = {"subject": "person:self", "predicate": "visits", "object": "place:1"}


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def test_reject_blocks_triple_when_rederived(conn: sqlcipher3.Connection) -> None:
    upsert_fact(conn, draft(), REGISTRY, now=NOW)
    apply_correction_conn(conn, "reject_fact", now=STAMP, **TRIPLE)

    again = upsert_fact(conn, draft(valid_from=NOW + 5 * DAY), REGISTRY, now=NOW + 5 * DAY)

    assert again is None
    assert current_facts(conn, at=NOW + timedelta(days=6)) == []


def test_confirm_lifts_block_when_answered_after_reject(conn: sqlcipher3.Connection) -> None:
    apply_correction_conn(conn, "reject_fact", now=STAMP, **TRIPLE)
    apply_correction_conn(conn, "confirm_fact", now=STAMP, **TRIPLE)

    again = upsert_fact(conn, draft(), REGISTRY, now=NOW)

    assert again is not None


def test_retract_refused_when_fact_derived(conn: sqlcipher3.Connection) -> None:
    upsert_fact(conn, draft(), REGISTRY, now=NOW)

    with pytest.raises(ValueError, match="reject"):
        apply_correction_conn(conn, "retract_fact", now=STAMP, at=STAMP, **TRIPLE)


def test_retract_ends_world_time_when_fact_is_owner_fact(conn: sqlcipher3.Connection) -> None:
    owner_fact = replace(draft(), trust_tier="user", support_count=2)
    upsert_fact(conn, owner_fact, REGISTRY, now=NOW)
    end = NOW + 3 * DAY
    apply_correction_conn(conn, "retract_fact", now=STAMP, at=utc_text(end), **TRIPLE)

    assert current_facts(conn, at=end + DAY) == []
    assert len(current_facts(conn, at=end - DAY)) == 1
    assert len(facts_as_known(conn, known_at=end + DAY, valid_at=end - DAY)) == 1


def test_replay_keeps_fact_when_confirm_is_newest(conn: sqlcipher3.Connection) -> None:
    apply_correction_conn(conn, "reject_fact", now=STAMP, **TRIPLE)
    apply_correction_conn(conn, "confirm_fact", now=STAMP, **TRIPLE)
    upsert_fact(conn, draft(), REGISTRY, now=NOW)  # a rebuild derived the fact again

    replay_conn(conn, now=STAMP)

    assert len(current_facts(conn, at=NOW + DAY)) == 1


def test_replay_expires_fact_when_reject_is_newest(conn: sqlcipher3.Connection) -> None:
    upsert_fact(conn, draft(), REGISTRY, now=NOW)
    apply_correction_conn(conn, "confirm_fact", now=STAMP, **TRIPLE)
    apply_correction_conn(conn, "reject_fact", now=STAMP, **TRIPLE)
    conn.execute("update facts set expired_at = null")  # a stale rebuild left it live

    replay_conn(conn, now=STAMP)

    assert current_facts(conn, at=NOW + DAY) == []


def test_state_lifts_block_when_owner_states_after_reject(conn: sqlcipher3.Connection) -> None:
    said = {"subject": "person:1", "predicate": "relation_to_self", "object": "relation:mother"}
    apply_correction_conn(conn, "reject_fact", now=STAMP, **said)
    apply_correction_conn(conn, "state_fact", now=STAMP, valid_from=STAMP, **said)

    assert [f.object for f in current_facts(conn, at=NOW + DAY)] == ["relation:mother"]
