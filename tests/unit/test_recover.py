from pathlib import Path

import pytest
from conftest import FakeKeyStore
from typer.testing import CliRunner

from pixelpal.cli import make_app
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.security.keys import recovery_code


def make_db(path: Path) -> str:
    """Create a real encrypted database with its own key store; return the recovery code."""
    owner_store = FakeKeyStore()
    return init_database(path, SQL_DIR / "schema", owner_store)


def test_recover_stores_key_when_recovery_code_is_valid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    db = tmp_path / "pixelpal.db"
    monkeypatch.setenv("PP_DB_PATH", str(db))
    code = make_db(db)
    assert key_store.key is None  # the key was lost: this store is empty

    result = CliRunner().invoke(make_app(lambda: key_store), ["recover"], input=code + "\n")

    assert result.exit_code == 0
    assert key_store.key is not None
    assert recovery_code(key_store.key) == code
    assert code not in result.output  # never echo the code
    assert key_store.key not in result.output


def test_recover_refuses_when_code_does_not_open_the_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    db = tmp_path / "pixelpal.db"
    monkeypatch.setenv("PP_DB_PATH", str(db))
    make_db(db)
    other_code = recovery_code("ab" * 32)  # a valid code, but for another key

    result = CliRunner().invoke(make_app(lambda: key_store), ["recover"], input=other_code + "\n")

    assert result.exit_code == 1
    assert key_store.key is None  # nothing stored
    assert "does not open" in result.output
    assert other_code not in result.output


def test_recover_refuses_when_code_is_not_valid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    db = tmp_path / "pixelpal.db"
    monkeypatch.setenv("PP_DB_PATH", str(db))
    make_db(db)

    result = CliRunner().invoke(make_app(lambda: key_store), ["recover"], input="garbage!\n")

    assert result.exit_code == 1
    assert key_store.key is None
    assert "not valid" in result.output
    assert "Traceback" not in result.output


def test_recover_refuses_when_database_does_not_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "missing.db"))

    result = CliRunner().invoke(
        make_app(lambda: key_store), ["recover"], input=recovery_code("ab" * 32) + "\n"
    )

    assert result.exit_code == 1
    assert key_store.key is None
    assert "no database" in result.output.lower()
    assert not (tmp_path / "missing.db").exists()  # opening must not create a new file
