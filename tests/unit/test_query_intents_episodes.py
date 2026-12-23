from datetime import UTC, datetime

import pytest
import sqlcipher3
from tests.unit.facts_helpers import add_self
from tests.unit.test_facts_episodes import DAY0, STAMP, add_episode, add_person, add_place
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.query.intents_episodes import RUNNERS
from pixelpal.query.types import Slot, Slots, TimeRange

NAMES = ("who_with", "last_seen_person", "count_events", "where_was_i", "timeline")


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def person_slot(person_id: int) -> Slots:
    return Slots(people=(Slot("person", person_id, "x", 100.0),))


def place_slot(place_id: int) -> Slots:
    return Slots(places=(Slot("place", place_id, "x", 100.0),))


def days(first: int, last: int) -> TimeRange:
    """Range from the start of day `first` to the start of day `last` after DAY0."""
    start = DAY0.replace(hour=0)
    return TimeRange(
        start=start.replace(day=start.day + first), end=start.replace(day=start.day + last)
    )


def test_runners_registered_when_module_loaded() -> None:
    assert set(NAMES) <= set(RUNNERS)


def test_count_events_counts_all_when_no_slot(conn: sqlcipher3.Connection) -> None:
    add_episode(conn, 1, 0)
    add_episode(conn, 2, 3)

    result = RUNNERS["count_events"](conn, Slots())

    assert result.rows == [{"count": 2}]
    assert result.episode_ids == (1, 2)


def test_count_events_filters_when_person_slot(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 2)
    add_episode(conn, 1, 0, people=(2,))
    add_episode(conn, 2, 3)

    result = RUNNERS["count_events"](conn, person_slot(2))

    assert result.rows == [{"count": 1}]
    assert result.episode_ids == (1,)


def test_count_events_filters_when_place_slot(conn: sqlcipher3.Connection) -> None:
    add_place(conn, 5)
    add_episode(conn, 1, 0, place=5)
    add_episode(conn, 2, 3)

    assert RUNNERS["count_events"](conn, place_slot(5)).rows == [{"count": 1}]


def test_count_events_filters_when_time_range(conn: sqlcipher3.Connection) -> None:
    add_episode(conn, 1, 0)
    add_episode(conn, 2, 5)

    result = RUNNERS["count_events"](conn, Slots(time=days(4, 7)))

    assert result.episode_ids == (2,)


def test_count_events_counts_overlap_when_episode_crosses_range_start(
    conn: sqlcipher3.Connection,
) -> None:
    add_episode(conn, 1, 0)  # 10:00 to 11:00 on DAY0
    inside = TimeRange(
        start=datetime(2026, 3, 1, 10, 30, tzinfo=UTC), end=datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
    )

    assert RUNNERS["count_events"](conn, Slots(time=inside)).rows == [{"count": 1}]


def test_count_events_declines_when_no_match_and_no_place_or_person(
    conn: sqlcipher3.Connection,
) -> None:
    # Nothing was resolved to count, so an unknown place must not read as a real zero.
    add_episode(conn, 1, 0)

    result = RUNNERS["count_events"](conn, Slots(time=days(20, 30)))

    assert result.rows == []
    assert result.episode_ids == ()


def test_count_events_zero_when_known_place_has_no_match(conn: sqlcipher3.Connection) -> None:
    add_place(conn, 7)
    add_episode(conn, 1, 0, place=7)
    add_episode(conn, 2, 25)  # a photo in the range, so the zero is real

    slots = Slots(places=(Slot("place", 7, "x", 100.0),), time=days(20, 30))

    assert RUNNERS["count_events"](conn, slots).rows == [{"count": 0}]


def test_who_with_lists_companions_when_person_slot(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    add_person(conn, 2)
    add_person(conn, 3)
    add_episode(conn, 1, 0, people=(1, 2))
    add_episode(conn, 2, 1, people=(1, 2, 3))
    add_episode(conn, 3, 2, people=(3,))

    result = RUNNERS["who_with"](conn, person_slot(1))

    assert result.rows == [
        {"person_id": 2, "name": None, "episodes": 2},
        {"person_id": 3, "name": None, "episodes": 1},
    ]
    assert result.episode_ids == (1, 2)


def test_who_with_skips_merged_person_when_merged_into_set(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 2)
    add_person(conn, 3)
    conn.execute("update persons set merged_into = 2 where id = 3")
    add_episode(conn, 1, 0, people=(2, 3))

    result = RUNNERS["who_with"](conn, Slots())

    assert [row["person_id"] for row in result.rows] == [2]


def test_who_with_filters_when_time_range(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 2)
    add_person(conn, 3)
    add_episode(conn, 1, 0, people=(2,))
    add_episode(conn, 2, 5, people=(3,))

    result = RUNNERS["who_with"](conn, Slots(time=days(4, 7)))

    assert [row["person_id"] for row in result.rows] == [3]


def test_last_seen_person_gives_latest_when_many(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 2)
    add_place(conn, 5)
    add_episode(conn, 1, 0, people=(2,))
    photo = add_episode(conn, 2, 4, people=(2,), place=5)

    result = RUNNERS["last_seen_person"](conn, person_slot(2))

    assert result.rows == [
        {
            "episode_id": 2,
            "start_utc": "2026-03-05T10:00:00Z",
            "end_utc": "2026-03-05T11:00:00Z",
            "place_name": "Cafe",
        }
    ]
    assert result.episode_ids == (2,)
    assert result.photo_ids == (photo,)


def test_last_seen_person_empty_when_no_person_slot(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 2)
    add_episode(conn, 1, 0, people=(2,))

    assert RUNNERS["last_seen_person"](conn, Slots()).rows == []


def test_last_seen_person_empty_when_no_match(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 2)
    add_episode(conn, 1, 0)

    assert RUNNERS["last_seen_person"](conn, person_slot(2)).rows == []


def test_last_seen_person_place_is_none_when_no_place(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 2)
    add_episode(conn, 1, 0, people=(2,))

    assert RUNNERS["last_seen_person"](conn, person_slot(2)).rows[0]["place_name"] is None


def test_where_was_i_counts_places_when_time_range(conn: sqlcipher3.Connection) -> None:
    add_place(conn, 5)
    add_place(conn, 6)
    add_episode(conn, 1, 0, place=5)
    add_episode(conn, 2, 1, place=5)
    add_episode(conn, 3, 2, place=6)
    add_episode(conn, 4, 3)  # no place: left out

    result = RUNNERS["where_was_i"](conn, Slots(time=days(0, 10)))

    assert result.rows == [
        {"place_id": 5, "place_name": "Cafe", "locality": None, "episodes": 2},
        {"place_id": 6, "place_name": "Cafe", "locality": None, "episodes": 1},
    ]
    assert result.episode_ids == (1, 2, 3, 4)


def test_where_was_i_empty_when_no_match(conn: sqlcipher3.Connection) -> None:
    add_place(conn, 5)
    add_episode(conn, 1, 0, place=5)

    assert RUNNERS["where_was_i"](conn, Slots(time=days(20, 30))).rows == []


def test_timeline_lists_oldest_first_when_many(conn: sqlcipher3.Connection) -> None:
    add_place(conn, 5)
    add_episode(conn, 2, 3)
    first = add_episode(conn, 1, 0, place=5)

    result = RUNNERS["timeline"](conn, Slots())

    assert [row["episode_id"] for row in result.rows] == [1, 2]
    assert set(result.rows[0]) == {
        "episode_id",
        "start_utc",
        "end_utc",
        "photo_count",
        "place_name",
    }
    assert result.rows[0]["place_name"] == "Cafe"
    assert result.photo_ids[0] == first


def test_timeline_stops_at_fifty_when_more_episodes(conn: sqlcipher3.Connection) -> None:
    for number in range(1, 56):
        add_episode(conn, number, number)

    result = RUNNERS["timeline"](conn, Slots())

    assert len(result.rows) == 50
    assert result.episode_ids[0] == 1
    assert len(result.photo_ids) == 50


def test_timeline_filters_when_person_and_place(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 2)
    add_place(conn, 5)
    add_episode(conn, 1, 0, people=(2,), place=5)
    add_episode(conn, 2, 1, people=(2,))
    add_episode(conn, 3, 2, place=5)
    both = Slots(people=person_slot(2).people, places=place_slot(5).places)

    assert RUNNERS["timeline"](conn, both).episode_ids == (1,)


def test_episode_place_is_most_photos_when_mixed(conn: sqlcipher3.Connection) -> None:
    add_place(conn, 5)
    add_place(conn, 6)
    add_episode(conn, 1, 0, place=5)
    conn.execute("insert into photos (content_hash, recorded_at) values ('extra1', ?)", (STAMP,))
    conn.execute("insert into photos (content_hash, recorded_at) values ('extra2', ?)", (STAMP,))
    conn.execute("insert into episode_photos values (1, 'extra1', 1)")
    conn.execute("insert into episode_photos values (1, 'extra2', 2)")
    for photo in ("extra1", "extra2"):
        conn.execute(
            "insert into photo_places (content_hash, score, place_id) values (?, 1, 6)", (photo,)
        )

    assert RUNNERS["where_was_i"](conn, Slots()).rows[0]["place_id"] == 6


def test_count_events_declines_unknown_entity_when_name_not_resolved(
    conn: sqlcipher3.Connection,
) -> None:
    add_episode(conn, 1, 0)

    result = RUNNERS["count_events"](conn, Slots(unresolved="moon base", time=days(20, 30)))

    assert result.rows == []
    assert result.decline == "unknown_entity"


def test_count_events_declines_no_coverage_when_no_photos_in_range(
    conn: sqlcipher3.Connection,
) -> None:
    add_place(conn, 7)
    add_episode(conn, 1, 0, place=7)

    result = RUNNERS["count_events"](conn, Slots(places=place_slot(7).places, time=days(20, 30)))

    assert result.rows == []
    assert result.decline == "no_coverage"


def test_count_events_declines_no_coverage_when_no_entity_and_no_photos_in_range(
    conn: sqlcipher3.Connection,
) -> None:
    add_episode(conn, 1, 0)

    assert RUNNERS["count_events"](conn, Slots(time=days(20, 30))).decline == "no_coverage"


def test_count_events_true_zero_when_photos_exist_but_no_episode_matches(
    conn: sqlcipher3.Connection,
) -> None:
    add_place(conn, 7)
    add_episode(conn, 1, 0, place=7)
    add_episode(conn, 2, 25)  # a photo in the range, at no place

    result = RUNNERS["count_events"](conn, Slots(places=place_slot(7).places, time=days(20, 30)))

    assert result.rows == [{"count": 0}]
    assert result.decline is None


def test_count_events_declines_when_place_resolves_but_second_name_does_not_and_count_is_zero(
    conn: sqlcipher3.Connection,
) -> None:
    add_place(conn, 7)
    add_episode(conn, 1, 0)

    result = RUNNERS["count_events"](
        conn, Slots(places=place_slot(7).places, unresolved="zed", time=days(0, 5))
    )

    assert result.rows == []
    assert result.decline == "unknown_entity"


def test_count_photos_declines_unknown_entity_when_name_unresolved_and_count_zero(
    conn: sqlcipher3.Connection,
) -> None:
    result = RUNNERS["count_photos"](conn, Slots(unresolved="moon base"))

    assert result.rows == []
    assert result.decline == "unknown_entity"


def test_count_events_declines_unknown_entity_when_name_unresolved_and_count_above_zero(
    conn: sqlcipher3.Connection,
) -> None:
    add_person(conn, 2)
    add_episode(conn, 1, 0, people=(2,))

    result = RUNNERS["count_events"](
        conn, Slots(people=person_slot(2).people, unresolved="atlantis")
    )

    assert result.rows == []
    assert result.decline == "unknown_entity"


def test_count_photos_declines_unknown_entity_when_name_unresolved_and_count_above_zero(
    conn: sqlcipher3.Connection,
) -> None:
    add_episode(conn, 1, 0)

    result = RUNNERS["count_photos"](conn, Slots(unresolved="atlantis"))

    assert result.rows == []
    assert result.decline == "unknown_entity"
