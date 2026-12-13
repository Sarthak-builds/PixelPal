# ruff: noqa: F811 - the face-stage fixtures are imported and used by name
import asyncio
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlcipher3
from tests.unit.test_face_stage import (  # noqa: F401 - fixtures used by name
    add_photo,
    db,
    rows,
    stage,
    writer,
)
from tests.unit.test_forget import HASH, KEY, OTHER, seed_fact, seed_photo
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.tombstones import add_tombstone, is_forgotten
from pixelpal.db.writer import Writer
from pixelpal.ingest.workers import run_stage
from pixelpal.memory.forget import forget_person_conn

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
STAMP = "2026-12-13T12:00:00Z"


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def seed_people(conn: sqlcipher3.Connection) -> None:
    """Person 1 (forgotten) has the face of HASH; person 2 (kept) has the face of OTHER."""
    seed_photo(conn, HASH)
    seed_photo(conn, OTHER)
    conn.execute("insert into persons (origin, recorded_at) values ('model', ?)", (STAMP,))
    conn.execute("update face_assignments set person_id = 2 where content_hash = ?", (OTHER,))
    conn.execute("delete from person_exemplars where face_key = ?", (f"{OTHER}:0",))
    conn.execute("insert into person_exemplars values (2, ?, ?)", (f"{OTHER}:0", STAMP))
    conn.execute("insert into person_aliases values (1, 'Gran', ?)", (STAMP,))
    conn.execute("insert into episode_people values (1, 1, 1)")
    conn.execute("insert into episode_people values (2, 2, 1)")
    seed_fact(conn, 1, [("photo", HASH)])
    conn.execute("update facts set subject = 'person:1' where id = 1")


def test_person_forget_keeps_photos_when_person_forgotten(conn: sqlcipher3.Connection) -> None:
    seed_people(conn)

    forget_person_conn(conn, 1, now=NOW, hmac_key=KEY)

    def count(sql: str) -> object:
        return conn.execute(sql).fetchone()[0]

    assert count("select count(*) from photos") == 2  # the photos stay
    assert count("select count(*) from persons where id = 1") == 0
    assert count("select count(*) from faces where content_hash = '" + HASH + "'") == 0
    assert count("select count(*) from faces where content_hash = '" + OTHER + "'") == 1
    assert count("select count(*) from face_assignments") == 1
    assert count("select count(*) from person_exemplars") == 1
    assert count("select count(*) from vec_face_sface") == 1
    assert count("select count(*) from person_aliases") == 0
    assert count("select count(*) from episode_people") == 1
    assert count("select count(*) from facts") == 0
    assert count("select count(*) from corrections where content_hash = '" + HASH + "'") == 0
    assert count("select count(*) from corrections where content_hash = '" + OTHER + "'") == 1


def test_face_tombstone_added_when_person_forgotten(conn: sqlcipher3.Connection) -> None:
    seed_people(conn)

    forget_person_conn(conn, 1, now=NOW, hmac_key=KEY)

    assert is_forgotten(conn, "faces", HASH, KEY)
    assert not is_forgotten(conn, "faces", OTHER, KEY)
    assert not is_forgotten(conn, "photo", HASH, KEY)  # the photo itself stays allowed


def test_faces_stage_stores_nothing_when_photo_has_faces_tombstone(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer)
    content_hash = str(rows(db, "select content_hash from photos")[0][0])
    writer.submit(lambda c: add_tombstone(c, "faces", content_hash, KEY, NOW)).result()

    report = asyncio.run(run_stage(writer, replace(stage(), hmac_key=lambda: KEY), lambda: NOW))

    assert report.done == 1  # the job ends; it is not retried for ever
    assert rows(db, "select count(*) from faces") == [(0,)]
    assert rows(db, "select count(*) from vec_face_sface") == [(0,)]
