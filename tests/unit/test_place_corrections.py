import pytest
import sqlcipher3
from tests.unit.test_cli_review import Db, db  # noqa: F401  (db is a fixture)
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.corrections import apply_correction_conn, replay_conn

NOW = "2026-12-13T12:00:00Z"
HASH = "ab" * 32


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    connection.execute("insert into photos (content_hash, recorded_at) values (?, ?)", (HASH, NOW))
    return connection


def derive(conn: sqlcipher3.Connection, poi_key: str | None = "node/1") -> None:
    """What the `places` stage leaves for the photo."""
    conn.execute("delete from photo_places where content_hash = ?", (HASH,))
    conn.execute(
        "insert into photo_places (content_hash, poi_key, locality, score)"
        " values (?, ?, 'Town', 0.8)",
        (HASH, poi_key),
    )


def chosen(conn: sqlcipher3.Connection) -> list[tuple[object, ...]]:
    sql = (
        "select pp.poi_key, p.name, pp.locality from photo_places pp"
        " left join places p on p.id = pp.place_id"
    )
    return [tuple(r) for r in conn.execute(sql).fetchall()]


def test_set_place_survives_when_places_are_rebuilt(conn: sqlcipher3.Connection) -> None:
    derive(conn)
    apply_correction_conn(conn, "set_place", now=NOW, content_hash=HASH, name="Gran's house")

    derive(conn)  # a rebuild drops the derived rows and writes new ones
    conn.execute("delete from photo_places")
    replay_conn(conn, now=NOW)

    assert chosen(conn) == [(None, "Gran's house", None)]
    kind, tier = conn.execute("select kind, trust_tier from places").fetchone()
    assert (kind, tier) == ("area", "user")


def test_rename_place_keeps_id_when_place_is_renamed(conn: sqlcipher3.Connection) -> None:
    apply_correction_conn(conn, "set_place", now=NOW, content_hash=HASH, name="Gran")
    (place_id,) = conn.execute("select id from places").fetchone()

    apply_correction_conn(conn, "rename_place", now=NOW, place_id=place_id, name="Grandma")

    assert conn.execute("select id, name from places").fetchall() == [(place_id, "Grandma")]
    assert conn.execute("select place_id from photo_places").fetchone()[0] == place_id


def test_corrections_replay_in_id_order_when_places_are_rebuilt(
    conn: sqlcipher3.Connection,
) -> None:
    apply_correction_conn(conn, "set_place", now=NOW, content_hash=HASH, name="First")
    apply_correction_conn(conn, "set_place", now=NOW, content_hash=HASH, name="Second")
    (first_id,) = conn.execute("select id from places where name = 'First'").fetchone()
    apply_correction_conn(conn, "rename_place", now=NOW, place_id=first_id, name="Third")
    conn.execute("delete from photo_places")

    replay_conn(conn, now=NOW)
    replay_conn(conn, now=NOW)  # idempotent

    assert [r[1] for r in chosen(conn)] == ["Second"]
    assert conn.execute("select name from places order by id").fetchall() == [
        ("Third",),
        ("Second",),
    ]
    assert conn.execute("select count(*) from corrections").fetchone()[0] == 3


def test_set_place_names_candidate_as_poi_when_key_matches(conn: sqlcipher3.Connection) -> None:
    conn.execute(
        "insert into place_candidates values (?, 1, 'node/7', 'Fake Cafe', 'cafe', 10.0, 0.9)",
        (HASH,),
    )

    apply_correction_conn(conn, "set_place", now=NOW, content_hash=HASH, name="node/7")

    assert conn.execute("select kind, poi_key, name, trust_tier from places").fetchall() == [
        ("poi", "node/7", "Fake Cafe", "user")
    ]
    assert chosen(conn)[0][0] == "node/7"


def test_set_place_undo_restores_derived_when_correction_is_undone(
    conn: sqlcipher3.Connection,
) -> None:
    derive(conn)
    apply_correction_conn(conn, "set_place", now=NOW, content_hash=HASH, name="Gran")

    apply_correction_conn(conn, "clear_place", now=NOW, content_hash=HASH)
    assert conn.execute("select count(*) from photo_places").fetchone()[0] == 0
    assert conn.execute("select status from jobs where stage = 'places'").fetchone()[0] == "pending"
    derive(conn)  # the requeued `places` job runs again
    replay_conn(conn, now=NOW)  # clear is the last row: the derived row stays

    assert conn.execute("select poi_key, place_id from photo_places").fetchall() == [
        ("node/1", None)
    ]
    assert conn.execute("select count(*) from corrections").fetchone()[0] == 2


def test_cli_set_place_prints_no_coordinates_when_command_runs(db: Db) -> None:  # noqa: F811
    conn = db.connect()
    conn.execute(
        "insert into photos (content_hash, recorded_at, gps_lat, gps_lon)"
        " values (?, ?, 12.3456, 65.4321)",
        (HASH, NOW),
    )
    conn.commit()
    conn.close()

    code, output = db.invoke("correct", "set-place", HASH[:12], "Gran's house")
    code2, output2 = db.invoke("correct", "rename-place", "1", "Grandma")

    assert (code, code2) == (0, 0)
    assert "12.34" not in output + output2 and "65.43" not in output + output2
    assert db.rows("select name from places") == [("Grandma",)]
    assert db.rows("select op, content_hash from corrections order by id") == [
        ("set_place", HASH),
        ("rename_place", None),
    ]


def test_cli_set_place_refuses_when_photo_unknown(db: Db) -> None:  # noqa: F811
    code, output = db.invoke("correct", "set-place", "ffffffffffff", "Gran")

    assert code != 0
    assert "no photo" in output
    assert db.rows("select count(*) from corrections") == [(0,)]
