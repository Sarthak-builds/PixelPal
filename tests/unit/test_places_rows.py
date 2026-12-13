from datetime import timedelta

import pytest
import sqlcipher3
from tests.unit.test_episodes_persist import PARAMS, START, add_burst
from tests.unit.test_faces_assign import NOW
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.consolidate import consolidate_connection

DAY = timedelta(days=1)


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def add_place_rows(
    conn: sqlcipher3.Connection, prefix: str, count: int, poi: str | None, locality: str | None
) -> None:
    for i in range(count):
        conn.execute(
            "insert into photo_places (content_hash, poi_key, locality, score) values (?,?,?,?)",
            (f"{prefix}{i}", poi, locality, 0.9),
        )


def add_candidate(conn: sqlcipher3.Connection, content_hash: str, poi: str, name: str) -> None:
    conn.execute(
        "insert into place_candidates (content_hash, rank, poi_key, name, category, distance_m,"
        " score) values (?, 1, ?, ?, 'cafe', 10.0, 0.9)",
        (content_hash, poi, name),
    )


def visit(
    conn: sqlcipher3.Connection, prefix: str, day: int, poi: str | None, locality: str | None
) -> None:
    add_burst(conn, prefix, START + day * DAY, 3)
    add_place_rows(conn, prefix, 3, poi, locality)
    if poi:
        add_candidate(conn, f"{prefix}0", poi, "Fake Cafe")


def places(conn: sqlcipher3.Connection) -> list[tuple[object, ...]]:
    sql = "select id, kind, poi_key, name, category, locality, trust_tier from places order by id"
    return [tuple(r) for r in conn.execute(sql).fetchall()]


def run(conn: sqlcipher3.Connection) -> None:
    consolidate_connection(conn, PARAMS, NOW)


def test_place_row_created_when_two_episodes_share_poi(conn: sqlcipher3.Connection) -> None:
    visit(conn, "a", 0, "node/1", "Fakeville")
    visit(conn, "b", 3, "node/1", "Fakeville")
    run(conn)
    assert places(conn) == [(1, "poi", "node/1", "Fake Cafe", "cafe", "Fakeville", "deterministic")]
    linked = conn.execute("select count(*) from photo_places where place_id = 1").fetchone()[0]
    assert linked == 6


def test_no_place_row_when_one_episode(conn: sqlcipher3.Connection) -> None:
    visit(conn, "a", 0, "node/1", "Fakeville")
    run(conn)
    assert places(conn) == []
    assert (
        conn.execute("select count(*) from photo_places where place_id is not null").fetchone()[0]
        == 0
    )


def test_area_place_created_from_locality_when_no_poi(conn: sqlcipher3.Connection) -> None:
    visit(conn, "a", 0, None, "Fakeville")
    visit(conn, "b", 3, None, "Fakeville")
    run(conn)
    assert places(conn) == [(1, "area", None, "Fakeville", None, "Fakeville", "deterministic")]
    linked = conn.execute("select count(*) from photo_places where place_id = 1").fetchone()[0]
    assert linked == 6


def test_user_place_untouched_when_places_are_rebuilt(conn: sqlcipher3.Connection) -> None:
    conn.execute(
        "insert into places (id, kind, poi_key, name, category, trust_tier, created_at_utc)"
        " values (7, 'poi', 'node/9', 'My Gym', 'gym', 'user', ?)",
        (NOW,),
    )
    visit(conn, "a", 0, "node/1", "Fakeville")
    run(conn)  # one episode at node/1 only: no derived row
    visit(conn, "b", 3, "node/9", "Fakeville")  # one episode at the user place
    run(conn)
    assert places(conn) == [(7, "poi", "node/9", "My Gym", "gym", None, "user")]
    assert conn.execute("select count(*) from photo_places where place_id = 7").fetchone()[0] == 3


def test_consolidate_gives_same_places_when_run_twice(conn: sqlcipher3.Connection) -> None:
    visit(conn, "a", 0, "node/1", "Fakeville")
    visit(conn, "b", 3, "node/1", "Fakeville")
    visit(conn, "c", 6, None, "Farton")
    visit(conn, "d", 9, None, "Farton")
    run(conn)
    first = places(conn)
    links = conn.execute("select content_hash, place_id from photo_places order by 1").fetchall()
    run(conn)
    assert len(first) == 2
    assert places(conn) == first
    assert (
        conn.execute("select content_hash, place_id from photo_places order by 1").fetchall()
        == links
    )


def test_derived_place_removed_when_episodes_drop_below_two(conn: sqlcipher3.Connection) -> None:
    visit(conn, "a", 0, "node/1", "Fakeville")
    visit(conn, "b", 3, "node/1", "Fakeville")
    run(conn)
    assert len(places(conn)) == 1
    conn.execute("delete from photo_places where content_hash like 'b%'")
    run(conn)
    assert places(conn) == []
    assert (
        conn.execute("select count(*) from photo_places where place_id is not null").fetchone()[0]
        == 0
    )


def test_derived_place_kept_when_a_correction_names_it(conn: sqlcipher3.Connection) -> None:
    visit(conn, "a", 0, "node/1", "Fakeville")
    visit(conn, "b", 3, "node/1", "Fakeville")
    run(conn)
    conn.execute(
        "insert into corrections (op, content_hash, payload, created_at) values"
        ' (\'rename_place\', null, \'{"place_id": 1, "name": "X"}\', ?)',
        (NOW,),
    )
    conn.execute("delete from photo_places where content_hash like 'b%'")
    run(conn)
    assert len(places(conn)) == 1
