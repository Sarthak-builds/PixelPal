import pytest
import sqlcipher3
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.query.slots import build_gazetteer, extract_slots

STAMP = "2026-12-13T12:00:00Z"


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def add_person(
    conn: sqlcipher3.Connection,
    person_id: int,
    name: str | None = None,
    *,
    merged_into: int | None = None,
) -> None:
    conn.execute(
        "insert into persons (id, display_name, origin, merged_into, recorded_at)"
        " values (?, ?, 'model', ?, ?)",
        (person_id, name, merged_into, STAMP),
    )


def add_alias(conn: sqlcipher3.Connection, person_id: int, alias: str) -> None:
    conn.execute(
        "insert into person_aliases (person_id, alias, added_at) values (?, ?, ?)",
        (person_id, alias, STAMP),
    )


def add_place(
    conn: sqlcipher3.Connection, place_id: int, name: str, locality: str | None = None
) -> None:
    conn.execute(
        "insert into places (id, kind, name, locality, trust_tier, created_at_utc)"
        " values (?, 'area', ?, ?, 'deterministic', ?)",
        (place_id, name, locality, STAMP),
    )


def add_relation(
    conn: sqlcipher3.Connection, person_id: int, relation: str, *, expired: bool = False
) -> None:
    conn.execute(
        "insert into facts (fact_key, subject, predicate, object, valid_from, recorded_at,"
        " expired_at, support_count, confidence, trust_tier)"
        " values (?, ?, 'relation_to_self', ?, ?, ?, ?, 1, 1.0, 'user')",
        (
            f"relation-{person_id}-{relation}",
            f"person:{person_id}",
            f"relation:{relation}",
            STAMP,
            STAMP,
            STAMP if expired else None,
        ),
    )


def test_gazetteer_lists_people_aliases_and_places(
    conn: sqlcipher3.Connection,
) -> None:
    add_person(conn, 1, "Ravi")
    add_person(conn, 2, "Meera")
    add_alias(conn, 2, "Meeru")
    add_place(conn, 10, "Goa", "Panaji")
    add_place(conn, 11, "Cafe")

    gazetteer = build_gazetteer(conn)

    assert gazetteer.people["ravi"] == 1
    assert gazetteer.people["meeru"] == 2
    assert gazetteer.places["goa"] == 10
    assert gazetteer.places["panaji"] == 10
    assert "cafe" in gazetteer.places


def test_relation_word_maps_to_person_with_relation_fact(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 7, "Maa")
    add_person(conn, 8, "Old")
    add_relation(conn, 7, "mother")
    add_relation(conn, 8, "mother", expired=True)

    gazetteer = build_gazetteer(conn)

    assert gazetteer.relations["mom"] == 7
    assert gazetteer.relations["mother"] == 7
    assert gazetteer.relations["mummy"] == 7
    assert gazetteer.relations["maa"] == 7
    assert "dad" not in gazetteer.relations


def test_cutoff_90_when_name_up_to_4_chars(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 1, "Ravi")
    add_person(conn, 2, "Meenakshi")
    gazetteer = build_gazetteer(conn)

    short = extract_slots("ravy photos", gazetteer)
    long = extract_slots("meenakshy photos", gazetteer)

    assert short.people == ()
    assert [slot.id for slot in long.people] == [2]
    assert long.people[0].score < 90


def test_two_candidates_within_5_points_marks_ambiguous(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 1, "Siddharta")
    add_person(conn, 2, "Siddharte")
    gazetteer = build_gazetteer(conn)

    slots = extract_slots("siddharth", gazetteer)

    assert slots.people == ()
    assert len(slots.ambiguous) == 2
    assert {slot.id for slot in slots.ambiguous} == {1, 2}


def test_token_boundary_required(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 1, "Ravi")
    gazetteer = build_gazetteer(conn)

    slots = extract_slots("ravikumar photos", gazetteer)

    assert slots.people == ()


def test_leftover_words_returned(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 1, "Ravi")
    add_place(conn, 10, "Goa", "Panaji")
    gazetteer = build_gazetteer(conn)

    slots = extract_slots("ravi and goa at sunset", gazetteer)

    assert slots.leftover == "and at sunset"


def test_merged_person_not_in_gazetteer(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 1, "Ravi")
    add_person(conn, 2, "Old Ravi", merged_into=1)
    add_alias(conn, 2, "oldie")
    gazetteer = build_gazetteer(conn)

    assert gazetteer.people["ravi"] == 1
    assert "old ravi" not in gazetteer.people
    assert "oldie" not in gazetteer.people
    assert 2 not in gazetteer.people.values()


def test_unresolved_holds_unknown_words_when_name_not_in_memory(
    conn: sqlcipher3.Connection,
) -> None:
    slots = extract_slots(
        "how many times did i go to moon base in september 2030", build_gazetteer(conn)
    )

    assert slots.unresolved == "moon base"


def test_unresolved_empty_when_only_question_and_time_words(conn: sqlcipher3.Connection) -> None:
    slots = extract_slots("how many times did i go out in march 2026", build_gazetteer(conn))

    assert slots.unresolved == ""


@pytest.mark.parametrize(
    "question",
    [
        "how many birthdays did i have in 2025",
        "how many trips did i take in 2025",
        "how many times didn't i go to the beach in 2025",
        "how many times did i go out with friends in march 2026",
    ],
)
def test_unresolved_empty_when_unknown_word_is_not_in_a_name_position(
    conn: sqlcipher3.Connection, question: str
) -> None:
    assert extract_slots(question, build_gazetteer(conn)).unresolved == ""


def test_unresolved_holds_whole_name_when_name_has_many_words(
    conn: sqlcipher3.Connection,
) -> None:
    slots = extract_slots(
        "how many times did i visit red fort delhi in 2025", build_gazetteer(conn)
    )

    assert slots.unresolved == "red fort delhi"


def test_unresolved_holds_only_unknown_name_when_other_name_resolves(
    conn: sqlcipher3.Connection,
) -> None:
    add_place(conn, 10, "Goa", "Panaji")
    slots = extract_slots("how many times did i go to goa with zed", build_gazetteer(conn))

    assert [p.id for p in slots.places] == [10]
    assert slots.unresolved == "zed"
