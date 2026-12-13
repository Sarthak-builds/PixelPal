import base64
from pathlib import Path

import pytest
import sqlcipher3
from conftest import FakeKeyStore

from pixelpal.db.connection import open_encrypted
from pixelpal.db.init import AlreadyInitialisedError, init_database
from pixelpal.db.sql import SQL_DIR


def write_schema(schema_dir: Path) -> Path:
    schema_dir.mkdir(parents=True, exist_ok=True)
    (schema_dir / "0001_things.sql").write_text("create table things(name text);", encoding="utf-8")
    return schema_dir


def test_init_stores_key_and_returns_recovery_code_when_db_missing(
    tmp_path: Path, key_store: FakeKeyStore
) -> None:
    db = tmp_path / "data" / "pixelpal.db"

    code = init_database(db, write_schema(tmp_path / "schema"), key_store)

    assert key_store.key is not None
    open_encrypted(db, key_store.key).close()  # the stored key opens the new database
    decoded = base64.b32decode(code.replace("-", "") + "====")  # recovery code carries the key
    assert decoded.hex() == key_store.key


def test_init_refuses_and_keeps_key_when_db_exists(tmp_path: Path, key_store: FakeKeyStore) -> None:
    db = tmp_path / "pixelpal.db"
    schema = write_schema(tmp_path / "schema")
    init_database(db, schema, key_store)
    first_key = key_store.key

    with pytest.raises(AlreadyInitialisedError):
        init_database(db, schema, key_store)

    assert key_store.key == first_key  # the old key must not be overwritten


def test_init_does_not_store_recovery_code_in_db_when_run(
    tmp_path: Path, key_store: FakeKeyStore
) -> None:
    db = tmp_path / "pixelpal.db"

    code = init_database(db, write_schema(tmp_path / "schema"), key_store)

    data = b"".join(p.read_bytes() for p in tmp_path.glob("pixelpal.db*"))
    assert code.encode() not in data
    assert code.replace("-", "").encode() not in data


def test_init_creates_photos_table_with_time_columns_when_real_schema_is_used(
    tmp_path: Path, key_store: FakeKeyStore
) -> None:
    db = tmp_path / "pixelpal.db"

    init_database(db, SQL_DIR / "schema", key_store)

    assert key_store.key is not None
    conn = open_encrypted(db, key_store.key)
    columns = {row[1] for row in conn.execute("pragma table_info(photos)")}
    conn.close()
    # ADR 0006 (identity), ADR 0008 (time source and confidence), ADR 0018 (GPS and camera).
    assert columns == {
        "content_hash",
        "taken_at_utc",
        "time_source",
        "time_confidence",
        "recorded_at",
        "gps_lat",
        "gps_lon",
        "camera_make",
        "camera_model",
    }


def test_init_leaves_nothing_behind_when_a_migration_fails(
    tmp_path: Path, key_store: FakeKeyStore
) -> None:
    db = tmp_path / "data" / "pixelpal.db"
    bad = tmp_path / "bad_schema"
    bad.mkdir()
    (bad / "0001_bad.sql").write_text("insert into missing_table values (1);", encoding="utf-8")

    db.parent.mkdir(parents=True)
    neighbour = db.parent / "pixelpal.db.bak"  # not made by init: it must survive the cleanup
    neighbour.write_bytes(b"keep me")

    with pytest.raises(sqlcipher3.Error):
        init_database(db, bad, key_store)

    assert not db.exists()
    assert neighbour.read_bytes() == b"keep me"  # no half-made database blocks a retry
    assert key_store.key is None  # and no orphan key is left in the key store
    init_database(db, write_schema(tmp_path / "good_schema"), key_store)  # a retry works
