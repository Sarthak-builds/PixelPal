# ruff: noqa: F811 - the conn fixture below shadows nothing; helpers are imported by name
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
import sqlcipher3
from tests.unit.facts_helpers import add_self
from tests.unit.test_facts_episodes import add_episode, add_person, add_place
from tests.unit.test_fts import connect_memory

from pixelpal.config import Settings
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.facts import FactDraft, upsert_fact
from pixelpal.memory.predicates import PREDICATES
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.query.fact_text import embed_fact_texts
from pixelpal.query.pipeline import PipelineDeps, ask

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=IST)
KEY = b"k" * 32
STAGES = ["normalize", "time", "slots", "intent", "plan", "render"]


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    add_self(connection)
    add_person(connection, 2)
    connection.execute("update persons set display_name = 'Ravi', visible = 1 where id = 2")
    add_place(connection, 1)
    connection.execute("update places set name = 'Cafe' where id = 1")
    # DAY0 is 2026-03-01: three episodes with Ravi at the cafe.
    for episode, day in ((1, 0), (2, 3), (3, 6)):
        add_episode(connection, episode, day, people=(2,), place=1)
    return connection


def deps(settings: Settings | None = None, embedder: object | None = None) -> PipelineDeps:
    return PipelineDeps(
        embedder=embedder or FakeEmbedder(),  # type: ignore[arg-type]
        settings=settings or Settings(),
        hmac_key=KEY,
        home_tz=IST,
    )


def count(conn: sqlcipher3.Connection, table: str) -> int:
    return int(conn.execute(f"select count(*) from {table}").fetchone()[0])  # noqa: S608


def test_pipeline_runs_all_stages_and_writes_answer_session_and_log(
    conn: sqlcipher3.Connection,
) -> None:
    outcome = ask(conn, deps(), "who was with Ravi", now=NOW)

    assert outcome.intent == "who_with" or outcome.intent == "find_photos"
    assert list(outcome.timings_ms) == STAGES
    assert outcome.answer.provenance_id is not None
    assert (count(conn, "answers"), count(conn, "sessions"), count(conn, "query_log")) == (1, 1, 1)


def test_count_events_counts_matching_episodes(conn: sqlcipher3.Connection) -> None:
    outcome = ask(conn, deps(), "how many times was I at Cafe", now=NOW)

    assert outcome.intent == "count_events"
    assert "3 events" in outcome.answer.text


def test_slot_only_followup_inherits_the_last_intent(conn: sqlcipher3.Connection) -> None:
    ask(conn, deps(), "how many times was I at Cafe", now=NOW)

    outcome = ask(conn, deps(), "Ravi", now=NOW)

    assert outcome.intent == "count_events"


def test_new_flag_ignores_the_last_session(conn: sqlcipher3.Connection) -> None:
    ask(conn, deps(), "how many times was I at Cafe", now=NOW)

    outcome = ask(conn, deps(), "Ravi", now=NOW, new=True)

    assert outcome.intent == "find_photos"


def test_year_option_is_a_hard_time_filter(conn: sqlcipher3.Connection) -> None:
    outcome = ask(conn, deps(), "how many times was I at Cafe", now=NOW, year=2025)

    # The seeded photos are all from 2026, so 2025 has no coverage (not a true zero).
    assert "no photos from that period" in outcome.answer.text
    assert any(c.kind == "time" and "2025-01-01" in c.label for c in outcome.answer.chips)


def test_question_with_no_intent_and_no_slot_gets_out_of_scope(
    conn: sqlcipher3.Connection,
) -> None:
    outcome = ask(conn, deps(), "blorp zing wibble", now=NOW)

    assert outcome.intent == "out_of_scope"
    assert outcome.answer.text == "I can't answer that yet."


def test_empty_day_offers_the_day_before_when_it_has_photos(
    conn: sqlcipher3.Connection,
) -> None:
    add_episode(conn, 9, 285, people=(), place=None)  # 2026-12-11, the day before "yesterday"

    outcome = ask(conn, deps(), "photos from yesterday", now=NOW)

    assert "the day before" in outcome.answer.text
    assert any(c.label == "the day before" for c in outcome.answer.chips)


def test_unclear_query_with_a_slot_and_nothing_found_asks_what_is_meant(
    conn: sqlcipher3.Connection,
) -> None:
    conn.execute("update places set name = 'Zorp' where id = 1")
    conn.execute("delete from episode_photos")

    outcome = ask(conn, deps(), "zorp", now=NOW)

    assert "not sure" in outcome.answer.text
    assert {c.slot_id for c in outcome.answer.chips if c.kind == "intent"} >= {"who_with"}


def test_query_log_holds_no_query_text(conn: sqlcipher3.Connection) -> None:
    ask(conn, deps(), "how many times was I at Cafe with Ravi", now=NOW)

    dump = str(conn.execute("select * from query_log").fetchall()).lower()

    assert "cafe" not in dump and "ravi" not in dump and "how many" not in dump


def test_fact_search_answers_when_no_intent_matches(conn: sqlcipher3.Connection) -> None:
    from tests.unit.test_query_fact_text import WordEmbedder  # a words-to-vector test fake

    embedder = WordEmbedder()
    upsert_fact(
        conn,
        FactDraft("person:1", "visits", "place:1", NOW, None, 3, 0.9, "deterministic"),
        PREDICATES,
        now=NOW,
    )
    embed_fact_texts(conn, embedder, NOW)
    strict = Settings().model_copy(update={"intent_min_score": 0.99})

    outcome = ask(conn, deps(strict, embedder), "visited episodes", now=NOW)

    assert outcome.intent == "fact_search"
    assert "visited" in outcome.answer.text.lower()
    assert outcome.plan.fact_ids
