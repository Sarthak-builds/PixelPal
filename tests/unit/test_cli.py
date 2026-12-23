from pathlib import Path

import pytest
from conftest import FakeKeyStore
from typer.testing import CliRunner

from pixelpal.cli import make_app
from pixelpal.security.keys import recovery_code


def test_init_shows_recovery_code_once_when_run_twice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "pixelpal.db"))
    runner = CliRunner()
    app = make_app(lambda: key_store)

    first = runner.invoke(app, ["init"])

    assert first.exit_code == 0
    assert key_store.key is not None
    code = recovery_code(key_store.key)
    assert first.output.count(code) == 1  # shown once
    second = runner.invoke(app, ["init"])
    assert second.exit_code != 0  # a second run is refused
    assert code not in second.output  # and does not show a code again


def test_init_stores_only_the_key_when_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    db = tmp_path / "pixelpal.db"
    monkeypatch.setenv("PP_DB_PATH", str(db))
    app = make_app(lambda: key_store)

    result = CliRunner().invoke(app, ["init"])

    assert result.exit_code == 0
    assert key_store.key is not None
    code = recovery_code(key_store.key)
    assert key_store.key != code  # the key store holds the hex key, not the typed-out code
    files = b"".join(p.read_bytes() for p in tmp_path.glob("pixelpal.db*"))
    assert code.encode() not in files
    assert key_store.key.encode() not in files  # and the key never sits in the DB file


def test_doctor_prints_report_and_exits_zero_when_not_initialised(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "pixelpal.db"))

    app = make_app(lambda: key_store, disk_free=lambda folder: 5 * 1024**3)
    result = CliRunner().invoke(app, ["doctor"])

    assert result.exit_code == 0
    assert "OK  sqlite-vec" in result.output


def test_cli_help_lists_only_kept_commands(key_store: FakeKeyStore) -> None:
    app = make_app(lambda: key_store)

    names = {command.name or command.callback.__name__ for command in app.registered_commands}

    assert names == {"init", "doctor", "backup", "recover", "serve", "launcher", "eval"}
    assert not app.registered_groups
