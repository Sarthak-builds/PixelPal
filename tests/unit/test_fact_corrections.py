import json

import pytest
import sqlcipher3
from tests.unit.test_facts import DAY, NOW, REGISTRY, draft
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.facts import upsert_fact
from pixelpal.times import utc_text

TRIPLE = {"subject": "person:self", "predicate": "visits", "object": "place:1"}


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def answer(conn: sqlcipher3.Connection, op: str) -> None:
    """Write an owner answer to the log. Phase 19 builds the command that does this."""
    conn.execute(
        "insert into corrections (op, payload, created_at) values (?, ?, ?)",
        (op, json.dumps(TRIPLE), utc_text(NOW)),
    )


def test_reject_blocks_triple_when_rederived(conn: sqlcipher3.Connection) -> None:
    answer(conn, "reject_fact")

    again = upsert_fact(conn, draft(valid_from=NOW + 5 * DAY), REGISTRY, now=NOW + 5 * DAY)

    assert again is None


def test_confirm_lifts_block_when_answered_after_reject(conn: sqlcipher3.Connection) -> None:
    answer(conn, "reject_fact")
    answer(conn, "confirm_fact")

    again = upsert_fact(conn, draft(), REGISTRY, now=NOW)

    assert again is not None
