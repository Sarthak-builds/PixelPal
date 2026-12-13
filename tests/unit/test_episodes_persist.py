from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import sqlcipher3
from conftest import FakeKeyStore
from eval.generator.gallery import generate_gallery
from eval.metrics.episodes import boundary_f1
from tests.unit.test_faces_assign import NOW, add_face, add_person, vec
from tests.unit.test_fts import connect_memory

from pixelpal.db.init import init_database
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.memory.consolidate import ConsolidateParams, consolidate, consolidate_connection
from pixelpal.memory.episodes import SegmenterConfig
from pixelpal.memory.episodes_persist import resegment
from pixelpal.memory.faces_assign import AssignParams
from pixelpal.times import utc_text

START = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)
CONFIG = SegmenterConfig()
ASSIGN = AssignParams(max_dist=0.637, min_faces=3, margin_min=0.05, max_exemplars=20)
PARAMS = ConsolidateParams(assign=ASSIGN, merge_dist=0.5)


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def add_photo(
    conn: sqlcipher3.Connection,
    name: str,
    at: datetime,
    *,
    source: str = "exif_offset",
    make: str | None = "Acme",
    model: str | None = None,
    point: tuple[float, float] | None = None,
) -> None:
    conn.execute(
        "insert into photos (content_hash, taken_at_utc, time_source, camera_make, camera_model,"
        " gps_lat, gps_lon, recorded_at) values (?, ?, ?, ?, ?, ?, ?, ?)",
        (name, utc_text(at), source, make, model, *(point or (None, None)), NOW),
    )


def add_burst(conn: sqlcipher3.Connection, prefix: str, start: datetime, count: int) -> None:
    for i in range(count):
        add_photo(conn, f"{prefix}{i}", start + timedelta(minutes=i))


def episode_sets(conn: sqlcipher3.Connection) -> dict[int, frozenset[str]]:
    sets: dict[int, set[str]] = {}
    for episode_id, content_hash in conn.execute(
        "select episode_id, content_hash from episode_photos"
    ).fetchall():
        sets.setdefault(episode_id, set()).add(content_hash)
    return {k: frozenset(v) for k, v in sets.items()}


def snapshot(conn: sqlcipher3.Connection) -> list[tuple[object, ...]]:
    rows: list[tuple[object, ...]] = []
    for sql in (
        "select * from episodes order by id",
        "select * from episode_photos order by episode_id, position",
        "select * from episode_people order by episode_id, person_id",
    ):
        rows += [tuple(r) for r in conn.execute(sql).fetchall()]
    return rows


def test_episodes_written_from_camera_photos_only_when_other_sources_exist(
    conn: sqlcipher3.Connection,
) -> None:
    add_burst(conn, "a", START, 3)
    add_burst(conn, "b", START + timedelta(hours=3), 3)
    add_photo(conn, "shot", START, source="filename", make=None)
    add_photo(conn, "nocam", START, make=None)
    add_photo(conn, "mtime", START, source="mtime")

    resegment(conn, CONFIG, NOW)

    sets = sorted(episode_sets(conn).values(), key=sorted)
    assert sets == [frozenset({"a0", "a1", "a2"}), frozenset({"b0", "b1", "b2"})]
    count, first = conn.execute("select count(*), min(photo_count) from episodes").fetchone()
    assert (count, first) == (2, 3)


def test_resegment_is_idempotent_when_run_twice(conn: sqlcipher3.Connection) -> None:
    add_burst(conn, "a", START, 4)
    add_burst(conn, "b", START + timedelta(hours=4), 4)

    resegment(conn, CONFIG, NOW)
    first = snapshot(conn)
    resegment(conn, CONFIG, "2026-12-14T12:00:00Z")

    assert snapshot(conn) == first


def test_episode_id_kept_when_ten_photos_added(conn: sqlcipher3.Connection) -> None:
    add_burst(conn, "a", START, 20)
    add_burst(conn, "b", START + timedelta(hours=4), 20)
    resegment(conn, CONFIG, NOW)
    before = episode_sets(conn)

    add_burst(conn, "n", START + timedelta(hours=4, minutes=30), 10)  # joins episode b
    resegment(conn, CONFIG, NOW)
    after = episode_sets(conn)

    assert set(after) == set(before)
    kept_b = next(i for i, s in before.items() if "b0" in s)
    assert len(after[kept_b]) == 30


def test_episode_people_from_face_assignments_when_faces_are_assigned(
    conn: sqlcipher3.Connection,
) -> None:
    add_burst(conn, "a", START, 3)
    add_burst(conn, "b", START + timedelta(hours=4), 3)
    faces = [add_face(conn, f"a{i}", vec(0, 9, 0.01 * i)) for i in range(3)]
    anna = add_person(conn, faces)
    ben = add_person(conn, [add_face(conn, "b0", vec(1)), add_face(conn, "b1", vec(1, 9, 0.1))])
    conn.execute("update persons set visible = 0 where id = ?", (ben,))

    resegment(conn, CONFIG, NOW)

    rows = conn.execute("select episode_id, person_id, face_count from episode_people").fetchall()
    first_episode = conn.execute(
        "select episode_id from episode_photos where content_hash = 'a0'"
    ).fetchone()[0]
    assert [tuple(r) for r in rows] == [(first_episode, anna, 3)]


def test_consolidate_rewrites_episodes_in_one_transaction_when_it_runs(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "pixelpal.db"
    store = FakeKeyStore()
    init_database(db_path, SQL_DIR / "schema", store)
    assert store.key is not None
    with Writer(db_path, store.key) as writer:

        def seed(c: sqlcipher3.Connection) -> None:
            add_burst(c, "a", START, 3)
            add_face(c, "a0", vec(0))

        writer.submit(seed).result()
        consolidate(writer, PARAMS)
        before = writer.submit(snapshot).result()

        def break_and_add(c: sqlcipher3.Connection) -> None:
            add_burst(c, "z", START + timedelta(days=1), 3)
            c.execute(
                "create trigger boom before insert on episode_people"
                " begin select raise(abort, 'boom'); end"
            )
            c.execute(
                "insert into persons (visible, origin, recorded_at) values (1, 'model', ?)",
                (NOW,),
            )
            c.execute(
                "insert into face_assignments (content_hash, face_index, person_id, assign_source,"
                " assigned_at) values ('a0', 0, 1, 'model', ?)",
                (NOW,),
            )

        writer.submit(break_and_add).result()
        with pytest.raises(sqlcipher3.Error, match="boom"):
            consolidate(writer, PARAMS)

        assert writer.submit(snapshot).result() == before


def test_gallery_boundary_f1_through_database_when_consolidate_runs(
    conn: sqlcipher3.Connection,
) -> None:
    gallery = generate_gallery(seed=7)
    for photo in gallery.photos:
        add_photo(
            conn,
            photo.content_id,
            photo.taken_at_utc,
            source=photo.time_source,
            make="Acme" if photo.camera else None,
            point=(photo.lat, photo.lon)
            if photo.lat is not None and photo.lon is not None
            else None,
        )

    consolidate_connection(conn, PARAMS, NOW)

    starts = [
        datetime.fromisoformat(r[0])
        for r in conn.execute("select start_utc from episodes order by start_utc").fetchall()
    ]
    score = boundary_f1(gallery.boundaries, starts[1:])
    assert score.f1 >= 0.85
