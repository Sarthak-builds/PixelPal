from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlcipher3
import sqlite_vec
from conftest import FakeKeyStore
from tests.unit.test_fts import connect_memory

from pixelpal.db.init import init_database
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.tombstones import is_forgotten
from pixelpal.db.writer import Writer
from pixelpal.memory.derivations import DerivationId, add_lineage, record_derivation
from pixelpal.memory.forget import dependents, forget_photo, forget_photo_conn, physical_sweep

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
HASH = "a1" * 32
OTHER = "b2" * 32
KEY = b"k" * 32


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def derive(conn: sqlcipher3.Connection, name: str, tag: str = "") -> DerivationId:
    found = record_derivation(conn, name, "1", {}, name + tag, now=NOW)
    assert found is not None
    return found


def test_closure_finds_dependents_when_lineage_walked(conn: sqlcipher3.Connection) -> None:
    add_lineage(conn, derive(conn, "episodes"), ("episode", "7"), [("photo", HASH)])
    add_lineage(conn, derive(conn, "facts"), ("fact", "3"), [("episode", "7")])
    add_lineage(conn, derive(conn, "other"), ("fact", "9"), [("photo", OTHER)])

    assert dependents(conn, "photo", HASH) == [("episode", "7"), ("fact", "3")]


def vec(size: int) -> bytes:
    return bytes(sqlite_vec.serialize_float32([0.1] * size))


def seed_photo(conn: sqlcipher3.Connection, h: str, canary: str = "CANARY") -> None:
    """One photo with a row in every table that holds per-photo data."""
    stamp = "2026-12-13T12:00:00Z"
    run = conn.execute
    run(
        "insert into photos (content_hash, recorded_at, gps_lat, gps_lon)"
        " values (?, ?, 12.9, 77.5)",
        (h, stamp),
    )
    run(
        "insert into files values (?, ?, 1, 1, 'present', ?, ?)",
        (f"C:/{canary}/{h[:4]}.jpg", h, stamp, stamp),
    )
    run("insert into jobs values (?, 'ocr', 'm', 'done', 0, ?)", (h, stamp))
    run(
        "insert into thumbnails (content_hash, size_px, jpeg, recorded_at)"
        " values (?, 256, x'00', ?)",
        (h, stamp),
    )
    run(
        "insert into photo_text"
        " (content_hash, text_masked, language, engine, model_id, recorded_at)"
        " values (?, ?, 'en', 'e', 'm', ?)",
        (h, f"{canary} text", stamp),
    )
    run("insert into vec_img_eg2_768 values (?, 2026, ?)", (h, vec(768)))
    run("insert into vec_txt_eg2_768 values (?, 2026, ?)", (h, vec(768)))
    run("insert into persons (origin, recorded_at) values ('model', ?)", (stamp,))
    run("insert into faces values (?, 0, 1, 1, 10, 10, 0.9, 50, 0.9, 1, x'00', ?, 'm')", (h, stamp))
    run("insert into vec_face_sface values (?, 1, ?)", (f"{h}:0", vec(128)))
    run("insert into face_assignments values (?, 0, 1, 'model', 0.9, 0, ?)", (h, stamp))
    run("insert into person_exemplars values (1, ?, ?)", (f"{h}:0", stamp))
    run("insert into id_detections values (?, 'aadhaar', 'XXXX', 'hmac', ?)", (h, stamp))
    run(
        "insert into doc_detections values (?, 'aadhaar', 0.9, 'XXXX', 'hmac', '[]', ?)", (h, stamp)
    )
    run(
        "insert into documents (doc_type, number_hmac, masked_number, recorded_at)"
        " values ('aadhaar', ?, 'XXXX', ?)",
        (h[:8], stamp),
    )
    run("insert into document_photos values ((select max(id) from documents), ?)", (h,))
    run("insert into place_candidates values (?, 1, 'k', 'Cafe', 'cafe', 10.0, 0.9)", (h,))
    run("insert into photo_places (content_hash, score) values (?, 0.9)", (h,))
    run(
        "insert into episodes (start_utc, end_utc, photo_count, created_at_utc)"
        " values (?, ?, 1, ?)",
        (stamp, stamp, stamp),
    )
    run("insert into episode_photos values ((select max(id) from episodes), ?, 0)", (h,))
    run(
        "insert into corrections (op, content_hash, face_index, payload, created_at)"
        " values ('assign_face', ?, 0, '{}', ?)",
        (h, stamp),
    )
    add_lineage(conn, derive(conn, "episodes", h[:4]), ("episode", h[:4]), [("photo", h)])


def tables_with_hash(conn: sqlcipher3.Connection) -> list[str]:
    names = [r[0] for r in conn.execute("select name from sqlite_master where type = 'table'")]
    out = []
    for name in names:
        columns = [r[1] for r in conn.execute(f'pragma table_info("{name}")')]
        if "content_hash" in columns and not name.startswith(("vec_", "fts_")) and name != "_":
            out.append(name)
    return out


def test_leaf_rows_gone_after_forget(conn: sqlcipher3.Connection) -> None:
    seed_photo(conn, HASH)
    seed_photo_other = conn  # a second photo must stay untouched
    seed_photo(seed_photo_other, OTHER)

    forget_photo_conn(conn, HASH, now=NOW, hmac_key=KEY)

    for table in tables_with_hash(conn):
        left = conn.execute(f'select count(*) from "{table}" where content_hash = ?', (HASH,))
        assert left.fetchone() == (0,), table
    assert conn.execute(
        "select count(*) from vec_img_eg2_768 where content_hash = ?", (HASH,)
    ).fetchone() == (0,)
    assert conn.execute(
        "select count(*) from vec_txt_eg2_768 where content_hash = ?", (HASH,)
    ).fetchone() == (0,)
    assert conn.execute("select count(*) from vec_face_sface").fetchone() == (1,)
    assert conn.execute(
        "select count(*) from person_exemplars where face_key like ?", (HASH + "%",)
    ).fetchone() == (0,)
    assert conn.execute("select count(*) from lineage where input_id = ?", (HASH,)).fetchone() == (
        0,
    )
    assert conn.execute("select count(*) from photos").fetchone() == (1,)
    assert conn.execute("select count(*) from episodes").fetchone() == (1,)
    assert conn.execute("select count(*) from documents").fetchone() == (1,)  # no photo, no entity


def seed_fact(conn: sqlcipher3.Connection, fact_id: int, inputs: list[tuple[str, str]]) -> None:
    conn.execute(
        "insert into facts (id, fact_key, subject, predicate, object, valid_from, recorded_at,"
        " support_count, confidence, trust_tier)"
        " values (?, ?, 'person:1', 'visits', 'place:1', ?, ?, 2, 0.9, 'deterministic')",
        (fact_id, f"k{fact_id}", "2026-12-13T12:00:00Z", "2026-12-13T12:00:00Z"),
    )
    add_lineage(conn, derive(conn, "facts", str(fact_id)), ("fact", str(fact_id)), inputs)


def test_dependent_facts_deleted_when_photo_forgotten(conn: sqlcipher3.Connection) -> None:
    seed_photo(conn, HASH)
    seed_photo(conn, OTHER)
    seed_fact(conn, 1, [("photo", HASH)])
    seed_fact(conn, 2, [("episode", HASH[:4])])  # through the episode of the photo
    seed_fact(conn, 3, [("photo", OTHER)])

    forget_photo_conn(conn, HASH, now=NOW, hmac_key=KEY)

    assert conn.execute("select id from facts").fetchall() == [(3,)]
    assert conn.execute("select count(*) from lineage where output_kind = 'fact'").fetchone() == (
        1,
    )


def test_tombstone_holds_keyed_hmac_when_photo_forgotten(conn: sqlcipher3.Connection) -> None:
    seed_photo(conn, HASH)

    forget_photo_conn(conn, HASH, now=NOW, hmac_key=KEY)

    rows = conn.execute("select kind, key_hmac from deletions").fetchall()
    assert len(rows) == 1 and rows[0][0] == "photo"
    assert HASH not in rows[0][1]
    assert is_forgotten(conn, "photo", HASH, KEY)
    assert not is_forgotten(conn, "photo", OTHER, KEY)
    assert not is_forgotten(conn, "photo", HASH, b"x" * 32)  # another key cannot read the tombstone


def test_sweep_finds_no_canary_when_photo_forgotten_in_file_db(tmp_path: Path) -> None:
    store = FakeKeyStore()
    path = tmp_path / "data" / "pixelpal.db"
    init_database(path, SQL_DIR / "schema", store)
    assert store.key is not None
    with Writer(path, store.key) as writer:
        writer.submit(lambda c: seed_photo(c, HASH, canary="CANARYTEXT")).result()
        writer.submit(lambda c: seed_photo(c, OTHER, canary="KEEPTEXT")).result()
        before = writer.submit(lambda c: physical_sweep(c, ["CANARYTEXT", HASH])).result()

        forget_photo(writer, HASH, hmac_key=KEY, now=NOW)
        wal = path.with_name(path.name + "-wal")
        assert not wal.exists() or wal.stat().st_size == 0  # compaction cut the WAL

        after = writer.submit(lambda c: physical_sweep(c, ["CANARYTEXT", HASH])).result()
        kept = writer.submit(lambda c: physical_sweep(c, ["KEEPTEXT"])).result()
    assert before != []  # control: the sweep does see the canary while the photo is there
    assert after == []
    assert kept != []  # the other photo stays
