from pathlib import Path

import pytest
from conftest import FakeKeyStore
from typer.testing import CliRunner

from pixelpal.cli import make_app


def test_backup_writes_snapshot_when_database_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "pixelpal.db"))
    runner = CliRunner()
    app = make_app(lambda: key_store)
    runner.invoke(app, ["init"])

    result = runner.invoke(app, ["backup"])

    assert result.exit_code == 0
    assert len(list((tmp_path / "backups").glob("pixelpal-*.db"))) == 1
    assert key_store.key is not None
    assert key_store.key not in result.output


def test_backup_fails_without_key_when_none_stored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    db = tmp_path / "pixelpal.db"
    db.write_bytes(b"x")
    monkeypatch.setenv("PP_DB_PATH", str(db))

    result = CliRunner().invoke(make_app(lambda: key_store), ["backup"])

    assert result.exit_code == 1
    assert not (tmp_path / "backups").exists()


def test_backup_fails_without_database_when_file_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "pixelpal.db"))
    key_store.set_key("ab" * 32)

    result = CliRunner().invoke(make_app(lambda: key_store), ["backup"])

    assert result.exit_code == 1
    assert "ab" * 32 not in result.output
