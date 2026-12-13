"""100 golden query plans (spec 07, ticket 7.14).

Each query's parse (normalized text, time range, slot ids, intent) is compared with a JSON file in
`tests/golden/queries/`. To rewrite the files after a deliberate change, run with
`PP_UPDATE_GOLDEN=1` and read the diff before you commit it.
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
import sqlcipher3
from tests.golden.queries import EXPECTED_INTENT, QUERIES
from tests.unit.test_facts_documents import add_self
from tests.unit.test_facts_episodes import add_person, add_place
from tests.unit.test_fts import connect_memory
from tests.unit.test_query_intent import BagOfWordsEmbedder

from pixelpal.config import Settings
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.facts import FactDraft, upsert_fact
from pixelpal.memory.predicates import PREDICATES
from pixelpal.query.pipeline import PipelineDeps, parse_query

GOLDEN_DIR = Path(__file__).resolve().parents[1] / "golden" / "queries"
IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=IST)
UPDATE = os.environ.get("PP_UPDATE_GOLDEN") == "1"


@pytest.fixture(scope="module")
def conn() -> sqlcipher3.Connection:
    """A fixed seed: owner, three people (one is 'mom'), three places."""
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    add_self(connection)
    for person_id, name in ((2, "Ravi"), (3, "Asha"), (4, "Meera")):
        add_person(connection, person_id)
        connection.execute(
            "update persons set display_name = ?, visible = 1 where id = ?", (name, person_id)
        )
    for place_id, name in ((1, "Blue Tokai Cafe"), (2, "Cubbon Park"), (3, "Phoenix Mall")):
        add_place(connection, place_id)
        connection.execute("update places set name = ? where id = ?", (name, place_id))
    mom = FactDraft("person:4", "relation_to_self", "relation:mother", NOW, None, 1, 1.0, "user")
    upsert_fact(connection, mom, PREDICATES, now=NOW)
    return connection


def plan_of(conn: sqlcipher3.Connection, query: str) -> dict[str, Any]:
    deps = PipelineDeps(BagOfWordsEmbedder(), Settings(), b"k" * 32, IST)
    state = parse_query(conn, deps, query, now=NOW)
    slots = state["slots"]
    time = state.get("time")
    return {
        "query": query,
        "text": state["text"],
        "time": None if time is None else [time.start.isoformat(), time.end.isoformat()],
        "people": [s.id for s in slots.people],
        "places": [s.id for s in slots.places],
        "document_types": [s.id for s in slots.document_types],
        "ambiguous": [s.text for s in slots.ambiguous],
        "leftover": slots.leftover,
        "intent": state["intent"],
        "intent_source": state["intent_source"],
    }


@pytest.mark.parametrize("index", range(len(QUERIES)), ids=lambda i: f"{i:03d}")
def test_plan_equals_golden_file_when_query_is_parsed(
    conn: sqlcipher3.Connection, index: int
) -> None:
    plan = plan_of(conn, QUERIES[index])
    path = GOLDEN_DIR / f"{index:03d}.json"
    if UPDATE:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    assert json.loads(path.read_text(encoding="utf-8")) == plan


def test_there_are_one_hundred_distinct_golden_queries() -> None:
    assert len(QUERIES) == 100 and len(set(QUERIES)) == 100
    assert len(list(GOLDEN_DIR.glob("*.json"))) == 100


@pytest.mark.parametrize("index", range(len(QUERIES)), ids=lambda i: f"{i:03d}")
def test_golden_intent_matches_the_hand_set_group_when_query_is_parsed(index: int) -> None:
    golden = json.loads((GOLDEN_DIR / f"{index:03d}.json").read_text(encoding="utf-8"))

    assert golden["intent"] == EXPECTED_INTENT[index], QUERIES[index]
