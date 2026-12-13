import json
from datetime import UTC, datetime, timedelta

import pytest
import sqlcipher3
from tests.unit.test_facts_documents import add_self
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.facts import current_facts
from pixelpal.memory.facts_episodes import derive_episode_facts

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
STAMP = "2026-12-13T12:00:00Z"
DAY0 = datetime(2026, 3, 1, 10, 0, tzinfo=UTC)


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def add_person(conn: sqlcipher3.Connection, person_id: int) -> None:
    conn.execute(
        "insert into persons (id, origin, recorded_at) values (?, 'model', ?)", (person_id, STAMP)
    )


def add_place(conn: sqlcipher3.Connection, place_id: int) -> None:
    conn.execute(
        "insert into places (id, kind, poi_key, name, trust_tier, created_at_utc)"
        " values (?, 'poi', ?, 'Cafe', 'deterministic', ?)",
        (place_id, f"poi{place_id}", STAMP),
    )


def add_episode(
    conn: sqlcipher3.Connection,
    episode_id: int,
    day: int,
    *,
    people: tuple[int, ...] = (),
    place: int | None = None,
) -> str:
    """One episode on `day` days after DAY0, with one photo, the given people and place."""
    start = DAY0 + timedelta(days=day)
    end = start + timedelta(hours=1)
    taken = start.strftime("%Y-%m-%dT%H:%M:%SZ")
    photo = f"photo{episode_id}"
    conn.execute(
        "insert into photos (content_hash, taken_at_utc, recorded_at) values (?, ?, ?)",
        (photo, taken, STAMP),
    )
    conn.execute(
        "insert into episodes (id, start_utc, end_utc, photo_count, created_at_utc)"
        " values (?, ?, ?, 1, ?)",
        (episode_id, taken, end.strftime("%Y-%m-%dT%H:%M:%SZ"), STAMP),
    )
    conn.execute("insert into episode_photos values (?, ?, 0)", (episode_id, photo))
    for person in people:
        conn.execute("insert into episode_people values (?, ?, 1)", (episode_id, person))
    if place is not None:
        conn.execute(
            "insert into photo_places (content_hash, score, place_id) values (?, 0.9, ?)",
            (photo, place),
        )
    return photo


def triples(conn: sqlcipher3.Connection) -> list[tuple[str, str, str]]:
    facts = current_facts(conn, at=NOW)
    return sorted((f.subject, f.predicate, f.object) for f in facts)


def test_companion_fact_after_three_episodes_on_two_days(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    add_person(conn, 2)
    add_person(conn, 3)
    for episode, day in ((1, 0), (2, 0), (3, 4)):  # three episodes on two days
        add_episode(conn, episode, day, people=(2,))
    add_episode(conn, 4, 9, people=(3,))  # person 3: one episode only

    derive_episode_facts(conn, now=NOW)

    assert triples(conn) == [("person:1", "companion_of", "person:2")]


def test_no_companion_fact_when_all_episodes_on_one_day(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    add_person(conn, 2)
    for episode in (1, 2, 3):
        add_episode(conn, episode, 0, people=(2,))

    derive_episode_facts(conn, now=NOW)

    assert triples(conn) == []


def test_visits_fact_after_two_episodes_at_place(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    add_place(conn, 1)
    add_place(conn, 2)
    add_episode(conn, 1, 0, place=1)
    add_episode(conn, 2, 3, place=1)
    add_episode(conn, 3, 5, place=2)  # place 2: one episode only

    derive_episode_facts(conn, now=NOW)

    assert triples(conn) == [("person:1", "visits", "place:1")]


def answer_home(conn: sqlcipher3.Connection, op: str, key: str, evidence: list[str]) -> None:
    payload = {
        "key": key,
        "lat": 12.9,
        "lon": 77.5,
        "distinct_nights": 6,
        "photo_count": 6,
        "evidence": evidence,
    }
    conn.execute(
        "insert into corrections (op, payload, created_at) values (?, ?, ?)",
        (op, json.dumps(payload), STAMP),
    )


def seed_home_photos(conn: sqlcipher3.Connection) -> list[str]:
    hashes = [f"night{i}" for i in range(6)]
    for i, h in enumerate(hashes):
        taken = (DAY0 + timedelta(days=i)).strftime("%Y-%m-%dT%H:%M:%SZ")
        conn.execute(
            "insert into photos (content_hash, taken_at_utc, recorded_at) values (?, ?, ?)",
            (h, taken, STAMP),
        )
    return hashes


def test_home_area_only_when_owner_confirmed(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    hashes = seed_home_photos(conn)
    derive_episode_facts(conn, now=NOW)
    assert triples(conn) == []  # nothing yet: no answer from the owner

    answer_home(conn, "confirm_home", hashes[0], hashes)
    derive_episode_facts(conn, now=NOW)

    assert triples(conn) == [("person:1", "home_area", f"home:{hashes[0][:12]}")]
    assert current_facts(conn, at=NOW)[0].trust_tier == "user"


def test_home_area_gone_when_owner_rejects_it_later(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    hashes = seed_home_photos(conn)
    answer_home(conn, "confirm_home", hashes[0], hashes)
    answer_home(conn, "reject_home", hashes[0], hashes)

    derive_episode_facts(conn, now=NOW)

    assert triples(conn) == []


def test_no_fact_when_self_unconfirmed(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 2)
    for episode, day in ((1, 0), (2, 1), (3, 2)):
        add_episode(conn, episode, day, people=(2,))

    assert derive_episode_facts(conn, now=NOW) == 0
    assert conn.execute("select count(*) from derivations").fetchone() == (0,)


def test_fact_links_to_photos_of_its_episodes_when_derived(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    add_place(conn, 1)
    add_episode(conn, 1, 0, place=1)
    add_episode(conn, 2, 3, place=1)

    derive_episode_facts(conn, now=NOW)

    links = conn.execute(
        "select input_kind, input_id from lineage where output_kind = 'fact' order by input_id"
    ).fetchall()
    assert links == [("photo", "photo1"), ("photo", "photo2")]


def test_rerun_writes_nothing_when_input_unchanged(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    add_place(conn, 1)
    add_episode(conn, 1, 0, place=1)
    add_episode(conn, 2, 3, place=1)
    assert derive_episode_facts(conn, now=NOW) == 1

    assert derive_episode_facts(conn, now=NOW) == 0
    assert conn.execute("select count(*), max(support_count) from facts").fetchone() == (1, 2)


def test_support_is_recomputed_total_when_new_episode_arrives(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    add_place(conn, 1)
    add_episode(conn, 1, 0, place=1)
    add_episode(conn, 2, 3, place=1)
    derive_episode_facts(conn, now=NOW)
    add_episode(conn, 3, 6, place=1)

    derive_episode_facts(conn, now=NOW + timedelta(days=1))

    assert conn.execute("select count(*), max(support_count) from facts").fetchone() == (1, 3)
