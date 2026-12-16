import pytest
import sqlcipher3
from tests.unit.test_facts_episodes import STAMP, add_person
from tests.unit.test_fts import connect_memory
from tests.unit.test_query_intents_episodes import days, person_slot, place_slot

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.query.intents_episodes import RUNNERS
from pixelpal.query.render import render
from pixelpal.query.types import PlanResult, Slots


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def add_photo(conn: sqlcipher3.Connection, name: str, taken_at_utc: str | None) -> None:
    conn.execute(
        "insert into photos (content_hash, taken_at_utc, recorded_at) values (?, ?, ?)",
        (name, taken_at_utc, STAMP),
    )


def add_face(conn: sqlcipher3.Connection, photo: str, index: int, person_id: int) -> None:
    conn.execute(
        "insert into face_assignments"
        " (content_hash, face_index, person_id, assign_source, assigned_at)"
        " values (?, ?, ?, 'model', ?)",
        (photo, index, person_id, STAMP),
    )


def test_count_photos_runner_registered_when_module_loaded() -> None:
    assert "count_photos" in RUNNERS


def test_count_photos_counts_all_when_no_slot(conn: sqlcipher3.Connection) -> None:
    add_photo(conn, "a", "2026-01-01T10:00:00Z")
    add_photo(conn, "b", None)

    assert RUNNERS["count_photos"](conn, Slots()).rows == [{"count": 2}]


def test_count_photos_counts_zero_when_no_photos(conn: sqlcipher3.Connection) -> None:
    assert RUNNERS["count_photos"](conn, Slots()).rows == [{"count": 0}]


def test_count_photos_filters_when_time_slot(conn: sqlcipher3.Connection) -> None:
    from tests.unit.test_facts_episodes import DAY0

    day = DAY0.replace(hour=12).strftime("%Y-%m-%dT%H:%M:%SZ")
    add_photo(conn, "in", day)
    add_photo(conn, "out", "2001-01-01T00:00:00Z")

    result = RUNNERS["count_photos"](conn, Slots(time=days(0, 1)))

    assert result.rows == [{"count": 1}]


def test_count_photos_counts_a_photo_once_when_person_has_two_faces_in_it(
    conn: sqlcipher3.Connection,
) -> None:
    add_person(conn, 2)
    add_photo(conn, "a", None)
    add_photo(conn, "b", None)
    add_face(conn, "a", 0, 2)
    add_face(conn, "a", 1, 2)

    assert RUNNERS["count_photos"](conn, person_slot(2)).rows == [{"count": 1}]


def test_count_photos_gives_no_answer_when_place_slot(conn: sqlcipher3.Connection) -> None:
    add_photo(conn, "a", None)

    assert RUNNERS["count_photos"](conn, place_slot(1)).rows == []


def test_count_photos_render_says_photos_when_count_is_many() -> None:
    answer = render("count_photos", PlanResult(rows=[{"count": 12}]), Slots())

    assert answer.text == "I found 12 photos."


def test_count_photos_render_says_photo_when_count_is_one() -> None:
    answer = render("count_photos", PlanResult(rows=[{"count": 1}]), Slots())

    assert answer.text == "I found 1 photo."
