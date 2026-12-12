from pathlib import Path

import pytest
from conftest import FakeKeyStore
from typer.testing import CliRunner, Result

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


def _backup_with_stored_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore, stored_key: str
) -> Result:
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "pixelpal.db"))
    app = make_app(lambda: key_store)
    runner = CliRunner()
    runner.invoke(app, ["init"])
    key_store.set_key(stored_key)
    return runner.invoke(app, ["backup"])


def test_backup_shows_clear_message_when_stored_key_is_wrong(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    wrong = "cd" * 32

    result = _backup_with_stored_key(tmp_path, monkeypatch, key_store, wrong)

    assert result.exit_code == 1
    assert "does not open" in result.output
    assert "Traceback" not in result.output
    assert wrong not in result.output
    assert not (tmp_path / "backups").exists()


def test_backup_shows_clear_message_when_stored_key_is_malformed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    bad = "not-a-key"

    result = _backup_with_stored_key(tmp_path, monkeypatch, key_store, bad)

    assert result.exit_code == 1
    assert "not valid" in result.output
    assert "Traceback" not in result.output
    assert not (tmp_path / "backups").exists()
