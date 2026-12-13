# ruff: noqa: F811 - the conn fixture is imported and used by name
from pathlib import Path

import pytest
import sqlcipher3
import typer
from conftest import FakeKeyStore
from tests.unit.test_forget import HASH, OTHER, seed_photo
from typer.testing import CliRunner

from pixelpal.cli import make_app
from pixelpal.db.connection import open_encrypted
from pixelpal.memory.forget import physical_sweep

pytestmark = pytest.mark.usefixtures("fast_scrypt")
Setup = tuple[typer.Typer, Path, FakeKeyStore]
CANARY = "CANARYTEXT"


@pytest.fixture
def setup(tmp_path: Path, key_store: FakeKeyStore) -> Setup:
    app = make_app(lambda: key_store, hmac_store_factory=lambda: FakeKeyStore())
    assert CliRunner().invoke(app, ["init"]).exit_code == 0
    path = tmp_path / "PixelPal" / "pixelpal.db"
    conn = open_encrypted(path, str(key_store.key))
    try:
        seed_photo(conn, HASH, canary=CANARY)
        seed_photo(conn, OTHER, canary="KEEPTEXT")
        conn.commit()
    finally:
        conn.close()
    return app, path, key_store


def query(path: Path, key_store: FakeKeyStore, sql: str) -> list[tuple[object, ...]]:
    conn: sqlcipher3.Connection = open_encrypted(path, str(key_store.key))
    try:
        return [tuple(r) for r in conn.execute(sql).fetchall()]
    finally:
        conn.close()


def test_forget_photo_removes_photo_when_confirmed_with_yes(setup: Setup) -> None:
    app, path, key_store = setup

    result = CliRunner().invoke(app, ["forget", "photo", HASH[:10], "--yes"])

    assert result.exit_code == 0
    assert query(path, key_store, "select content_hash from photos") == [(OTHER,)]
    assert HASH not in result.output  # the id is not printed back


def test_forget_keeps_photo_when_owner_answers_no(setup: Setup) -> None:
    app, path, key_store = setup

    result = CliRunner().invoke(app, ["forget", "photo", HASH[:10]], input="n\n")

    assert result.exit_code == 1
    assert query(path, key_store, "select count(*) from photos") == [(2,)]


def test_forget_exits_one_when_photo_unknown(setup: Setup) -> None:
    app, _, _ = setup

    result = CliRunner().invoke(app, ["forget", "photo", "ffffffff", "--yes"])

    assert result.exit_code == 1
    assert "no photo matches" in result.output


def test_forget_warns_when_older_backups_exist(setup: Setup) -> None:
    app, _, _ = setup
    assert CliRunner().invoke(app, ["backup"]).exit_code == 0

    result = CliRunner().invoke(app, ["forget", "photo", HASH[:10], "--yes"])

    assert "Warning" in result.output and "1 backup" in result.output


def test_deletion_canary_golden_when_photo_forgotten_through_cli(setup: Setup) -> None:
    app, path, key_store = setup
    CliRunner().invoke(app, ["forget", "photo", HASH[:10], "--yes"])

    conn: sqlcipher3.Connection = open_encrypted(path, str(key_store.key))
    try:
        left = physical_sweep(conn, [CANARY, HASH])
    finally:
        conn.close()
    wal = path.with_name(path.name + "-wal")
    assert left == []
    assert not wal.exists() or wal.stat().st_size == 0  # the checkpoint cut the WAL
    assert CANARY.encode() not in path.read_bytes()  # and the file is encrypted anyway
