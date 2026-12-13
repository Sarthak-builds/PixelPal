from datetime import UTC, datetime

import pytest
import sqlcipher3
from tests.unit.test_facts_documents import STAMP, add_document, add_self
from tests.unit.test_facts_episodes import add_episode, add_person, add_place
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.facts_documents import derive_holds_facts
from pixelpal.query.plan import RUNNERS, run_intent
from pixelpal.query.types import PlanResult, Slot, Slots

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
DOC_PHOTO = {"docphoto": "2024-05-01T10:00:00Z"}


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def doc_type_slot(name: str) -> Slots:
    return Slots(document_types=(Slot("document_type", name, name, 100.0),))


def person_slot(person_id: int) -> Slots:
    return Slots(people=(Slot("person", person_id, "name", 100.0),))


def place_slot(place_id: int) -> Slots:
    return Slots(places=(Slot("place", place_id, "Cafe", 100.0),))


def test_find_document_returns_only_masked_number(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    document_id = add_document(conn, "aadhaar", masked="XXXX XXXX 1234")

    result = run_intent(conn, "find_document", Slots())

    assert result.rows == [
        {
            "document_id": document_id,
            "doc_type": "aadhaar",
            "masked_number": "XXXX XXXX 1234",
            "photo_count": 1,
        }
    ]
    values = " ".join(str(value) for row in result.rows for value in row.values())
    assert "hmac" not in values
    assert "123412341234" not in values


def test_find_document_without_type_slot_returns_every_document(
    conn: sqlcipher3.Connection,
) -> None:
    add_self(conn)
    add_document(conn, "aadhaar", masked="XXXX XXXX 1234")
    add_document(conn, "pan", masked="ABCDE1234F", photos={"panphoto": None})

    result = run_intent(conn, "find_document", Slots())

    assert [row["doc_type"] for row in result.rows] == ["aadhaar", "pan"]


def test_find_document_filters_by_type_slot(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    add_document(conn, "aadhaar", masked="XXXX XXXX 1234")
    pan_id = add_document(conn, "pan", masked="ABCDE1234F", photos={"panphoto": None})

    result = run_intent(conn, "find_document", doc_type_slot("pan"))

    assert [row["document_id"] for row in result.rows] == [pan_id]


def test_find_document_returns_holds_fact_and_photo_ids(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    add_document(conn, "aadhaar", masked="XXXX XXXX 1234")
    derive_holds_facts(conn, now=NOW)
    fact_id = int(conn.execute("select id from facts").fetchone()[0])

    result = run_intent(conn, "find_document", Slots())

    assert result.fact_ids == (fact_id,)
    assert result.photo_ids == ("h1",)


def test_about_entity_person_gives_neighbourhood_when_person_slot(
    conn: sqlcipher3.Connection,
) -> None:
    add_self(conn)
    add_person(conn, 2)
    conn.execute("update persons set display_name = 'Asha' where id = 2")
    add_place(conn, 1)
    add_episode(conn, 1, 0, people=(1, 2), place=1)
    add_document(conn, "pan", masked="ABCDE1234F", photos=DOC_PHOTO)
    derive_holds_facts(conn, now=NOW)

    result = run_intent(conn, "about_entity", person_slot(1))

    kinds = {row["kind"] for row in result.rows}
    assert {"episode", "person", "place", "document", "fact"} <= kinds
    episodes = [row for row in result.rows if row["kind"] == "episode"]
    companions = [row for row in result.rows if row["kind"] == "person"]
    places = [row for row in result.rows if row["kind"] == "place"]
    documents = [row for row in result.rows if row["kind"] == "document"]
    assert (episodes[0]["id"], episodes[0]["depth"]) == (1, 1)
    assert episodes[0]["label"] == "episode 2026-03-01"
    assert (companions[0]["id"], companions[0]["depth"], companions[0]["label"]) == (
        2,
        2,
        "Asha",
    )
    assert (places[0]["label"], places[0]["depth"]) == ("Cafe", 1)
    assert (documents[0]["label"], documents[0]["detail"]) == ("pan", "ABCDE1234F")
    assert result.episode_ids == (1,)
    assert result.fact_ids == (1,)


def test_about_entity_place_gives_episodes_and_persons_when_place_slot(
    conn: sqlcipher3.Connection,
) -> None:
    add_person(conn, 2)
    conn.execute("update persons set display_name = 'Asha' where id = 2")
    add_place(conn, 1)
    add_episode(conn, 1, 0, people=(2,), place=1)
    add_episode(conn, 2, 4, people=(2,), place=1)

    result = run_intent(conn, "about_entity", place_slot(1))

    episodes = [row for row in result.rows if row["kind"] == "episode"]
    persons = [row for row in result.rows if row["kind"] == "person"]
    assert [row["id"] for row in episodes] == [2, 1]
    assert all(row["depth"] == 1 for row in episodes)
    assert (persons[0]["id"], persons[0]["depth"], persons[0]["label"]) == (2, 2, "Asha")
    assert result.episode_ids == (2, 1)


def test_about_entity_document_type_gives_documents_and_holder(
    conn: sqlcipher3.Connection,
) -> None:
    add_self(conn)
    document_id = add_document(conn, "pan", masked="ABCDE1234F", photos=DOC_PHOTO)
    derive_holds_facts(conn, now=NOW)

    result = run_intent(conn, "about_entity", doc_type_slot("pan"))

    documents = [row for row in result.rows if row["kind"] == "document"]
    holders = [row for row in result.rows if row["kind"] == "person"]
    assert (documents[0]["id"], documents[0]["label"]) == (document_id, "pan")
    assert (holders[0]["id"], holders[0]["depth"]) == (1, 2)
    assert result.fact_ids == (1,)
    assert result.photo_ids == ("docphoto",)


def test_about_entity_without_slot_gives_empty_rows(conn: sqlcipher3.Connection) -> None:
    assert run_intent(conn, "about_entity", Slots()) == PlanResult()


def test_about_entity_returns_at_most_20_rows_per_kind(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    for index in range(25):
        conn.execute(
            "insert into facts (fact_key, subject, predicate, object, valid_from, recorded_at,"
            " support_count, confidence, trust_tier) values (?, ?, 'visits', ?, ?, ?, 1, 1.0,"
            " 'deterministic')",
            (f"key{index}", "person:1", f"place:{index}", STAMP, STAMP),
        )

    result = run_intent(conn, "about_entity", person_slot(1))

    counts: dict[str, int] = {}
    for row in result.rows:
        counts[row["kind"]] = counts.get(row["kind"], 0) + 1
    assert counts["fact"] == 20
    assert all(count <= 20 for count in counts.values())


def test_intent_runners_are_registered_for_both_names() -> None:
    assert callable(RUNNERS["find_document"])
    assert callable(RUNNERS["about_entity"])


def test_about_entity_returns_the_latest_10_episodes_when_person_has_more(
    conn: sqlcipher3.Connection,
) -> None:
    add_self(conn)
    add_person(conn, 2)
    for episode in range(1, 13):
        add_episode(conn, episode, episode, people=(2,))

    result = run_intent(conn, "about_entity", person_slot(2))

    episodes = [r for r in result.rows if r["kind"] == "episode"]
    assert len(episodes) == 10
    assert {int(r["id"]) for r in episodes} == set(range(3, 13))  # the newest ten
