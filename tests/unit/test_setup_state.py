from pathlib import Path

import pytest
from conftest import FakeKeyStore

from pixelpal.config import Settings
from pixelpal.setup.config_file import write_config
from pixelpal.setup.state import (
    SetupError,
    Situation,
    Step,
    detect,
    initialise,
    is_complete,
    next_step,
    read_step,
)


def _settings(tmp_path: Path) -> Settings:
    return Settings(db_path=tmp_path / "data" / "pixelpal.db")


def test_detect_fresh_when_no_key_and_no_database(tmp_path: Path) -> None:
    assert detect(_settings(tmp_path), FakeKeyStore()) is Situation.FRESH


def test_detect_key_without_db_when_only_a_key_exists(tmp_path: Path) -> None:
    store = FakeKeyStore()
    store.set_key("ab" * 32)
    assert detect(_settings(tmp_path), store) is Situation.KEY_WITHOUT_DB


def test_initialise_creates_database_and_returns_code_when_fresh(tmp_path: Path) -> None:
    store, settings = FakeKeyStore(), _settings(tmp_path)
    code = initialise(settings, store)
    assert settings.db_path.exists() and store.get_key() is not None
    assert len(code.replace("-", "")) == 52
    assert detect(settings, store) is Situation.INITIALISED


def test_initialise_refuses_and_keeps_key_when_key_exists_without_database(
    tmp_path: Path,
) -> None:
    store = FakeKeyStore()
    store.set_key("ab" * 32)
    with pytest.raises(SetupError):
        initialise(_settings(tmp_path), store)
    assert store.get_key() == "ab" * 32


def test_initialise_replaces_old_key_when_person_confirmed(tmp_path: Path) -> None:
    store = FakeKeyStore()
    store.set_key("ab" * 32)
    initialise(_settings(tmp_path), store, replace_old_key=True)
    assert store.get_key() != "ab" * 32


def test_initialise_refuses_when_database_already_exists(tmp_path: Path) -> None:
    store, settings = FakeKeyStore(), _settings(tmp_path)
    initialise(settings, store)
    with pytest.raises(SetupError):
        initialise(settings, store, replace_old_key=True)


def test_read_step_returns_stored_step_when_file_has_it(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    write_config(path, {}, {"step": "recovery"})
    assert read_step(path) is Step.RECOVERY


def test_read_step_returns_none_when_file_is_missing_or_step_unknown(tmp_path: Path) -> None:
    assert read_step(tmp_path / "none.toml") is None
    path = tmp_path / "config.toml"
    write_config(path, {}, {"step": "nonsense"})
    assert read_step(path) is None


def test_complete_when_initialised_by_cli_and_no_step_recorded() -> None:
    assert is_complete(Situation.INITIALISED, None)
    assert is_complete(Situation.INITIALISED, Step.FINISHED)
    assert not is_complete(Situation.INITIALISED, Step.DONE)
    assert not is_complete(Situation.INITIALISED, Step.RECOVERY)
    assert not is_complete(Situation.FRESH, None)


def test_next_step_follows_the_order_and_stops_at_done() -> None:
    assert next_step(Step.WELCOME) is Step.FOLDERS
    assert next_step(Step.DONE) is Step.FINISHED
    assert next_step(Step.FINISHED) is Step.FINISHED
