"""The file memory must not touch the database, key or backups of the earlier product (spec 16)."""

from pathlib import Path

import pytest
from conftest import FakeKeyStore
from typer.testing import CliRunner

import pixelpal.db.backup as backup_module
import pixelpal.db.connection as connection_module
from pixelpal.cli import make_app
from pixelpal.db.backup import backup_database
from pixelpal.db.connection import open_encrypted
from pixelpal.security.keys import KEYRING_HMAC_USER, KEYRING_USER, generate_key

OLD_BYTES = b"an old database that must stay as it is"


def old_database(tmp_path: Path) -> Path:
    old = tmp_path / "PixelPal" / "pixelpal.db"  # conftest points LOCALAPPDATA at tmp_path
    old.parent.mkdir(parents=True)
    old.write_bytes(OLD_BYTES)
    return old


def test_init_creates_new_db_when_old_database_exists(
    tmp_path: Path, key_store: FakeKeyStore
) -> None:
    old = old_database(tmp_path)

    result = CliRunner().invoke(make_app(lambda: key_store), ["init"])

    assert result.exit_code == 0
    assert (old.parent / "memory.db").is_file()
    assert old.read_bytes() == OLD_BYTES


def test_init_never_opens_old_db_path(
    tmp_path: Path, key_store: FakeKeyStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = old_database(tmp_path)
    opened: list[Path] = []
    real_connect = connection_module.sqlcipher3.connect

    def recording_connect(path: str, *args: object, **kwargs: object) -> object:
        opened.append(Path(path))
        return real_connect(path, *args, **kwargs)

    monkeypatch.setattr(connection_module.sqlcipher3, "connect", recording_connect)
    app = make_app(lambda: key_store)

    for command in ("init", "doctor", "backup"):
        assert CliRunner().invoke(app, [command]).exit_code == 0

    assert opened and old not in opened


def test_keyring_entry_name_differs_from_earlier_product() -> None:
    assert KEYRING_USER != "db-key"
    assert KEYRING_HMAC_USER != "id-hmac-key"


def test_backup_keeps_earlier_snapshots_when_pruning(tmp_path: Path) -> None:
    folder = tmp_path / backup_module.BACKUP_DIR_NAME
    folder.mkdir()
    earlier = folder / "pixelpal-20261201T000000000000Z.db"
    earlier.write_bytes(OLD_BYTES)
    db, key = tmp_path / "memory.db", generate_key()
    open_encrypted(db, key).close()

    for _ in range(4):
        backup_database(db, key)

    assert earlier.read_bytes() == OLD_BYTES
