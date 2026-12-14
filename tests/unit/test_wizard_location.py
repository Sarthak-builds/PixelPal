from html import escape
from pathlib import Path

import pytest
from conftest import Wizard

from pixelpal.setup.state import Step

DB_FILE = "pixelpal.db"


@pytest.fixture
def local_app_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The default data folder is under LOCALAPPDATA, so point it at a temp folder."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    return tmp_path / "local" / "PixelPal"


def _at_location(wizard: Wizard) -> None:
    wizard.ctx.store.set_step(Step.LOCATION)


def _save_folder(wizard: Wizard, folder: Path) -> None:
    wizard.ctx.store.update(db_path=str(folder / DB_FILE))


def test_default_folder_is_shown_when_nothing_is_saved(
    wizard: Wizard, local_app_data: Path
) -> None:
    _at_location(wizard)
    r = wizard.client.get("/setup/location")
    assert r.status_code == 200
    assert escape(str(local_app_data)) in r.text


def test_low_space_blocks_next(wizard: Wizard, local_app_data: Path) -> None:
    _at_location(wizard)
    wizard.disk.free_gb = 0.5
    r = wizard.client.post("/setup/location/next")
    assert r.status_code == 422
    assert wizard.ctx.current_step() is Step.LOCATION
    assert "db_path" not in wizard.ctx.store.values()


def test_not_writable_blocks_next(wizard: Wizard, local_app_data: Path) -> None:
    _at_location(wizard)
    wizard.disk.writable = False
    r = wizard.client.post("/setup/location/next")
    assert r.status_code == 422
    assert wizard.ctx.current_step() is Step.LOCATION


def test_pick_saves_db_path_in_config(wizard: Wizard, tmp_path: Path) -> None:
    _at_location(wizard)
    folder = tmp_path / "Photo Store"
    wizard.picker.queue.append(folder)
    r = wizard.client.post("/setup/location/pick")
    assert r.status_code == 200
    assert wizard.ctx.store.values()["db_path"] == str(folder / DB_FILE)


def test_next_saves_default_db_path_and_advances(wizard: Wizard, local_app_data: Path) -> None:
    _at_location(wizard)
    r = wizard.client.post("/setup/location/next")
    assert r.status_code == 204
    assert r.headers["HX-Redirect"] == "/setup/recovery"
    assert wizard.ctx.store.values()["db_path"] == str(local_app_data / DB_FILE)
    assert wizard.ctx.current_step() is Step.RECOVERY
    assert wizard.keys.get_key() is not None  # the database and its key were made here


def test_existing_database_in_folder_is_refused(
    wizard: Wizard, tmp_path: Path, local_app_data: Path
) -> None:
    _at_location(wizard)
    folder = tmp_path / "old"
    _save_folder(wizard, folder)
    wizard.disk.existing.add(str(folder / DB_FILE))
    r = wizard.client.post("/setup/location/next")
    assert r.status_code == 422
    assert "A PixelPal database is already in this folder" in r.text
    assert wizard.ctx.current_step() is Step.LOCATION


def test_message_has_no_path_text_for_low_space(
    wizard: Wizard, tmp_path: Path, local_app_data: Path
) -> None:
    _at_location(wizard)
    folder = tmp_path / "Secret Photos"
    _save_folder(wizard, folder)
    wizard.disk.free_gb = 0.5
    r = wizard.client.post("/setup/location/next")
    assert r.status_code == 422
    assert "Not enough free space" in r.text
    assert str(folder) not in r.text
    assert escape(str(folder)) not in r.text


def test_page_is_blocked_before_its_step(wizard: Wizard) -> None:
    r = wizard.client.get("/setup/location", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/setup/welcome"


def test_pick_is_refused_when_a_computer_setting_overrides_the_folder(
    wizard: Wizard, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "forced" / "pixelpal.db"))
    wizard.ctx.store.set_step(Step.LOCATION)
    wizard.picker.queue.append(tmp_path / "chosen")
    r = wizard.client.post("/setup/location/pick")
    assert r.status_code == 422 and "PP_DB_PATH" in r.text


def test_next_refuses_and_keeps_old_key_when_a_key_exists_without_database(
    wizard: Wizard, local_app_data: Path
) -> None:
    _at_location(wizard)
    wizard.keys.set_key("ab" * 32)
    r = wizard.client.post("/setup/location/next")
    assert r.status_code == 422 and wizard.keys.get_key() == "ab" * 32


def test_next_replaces_the_old_key_when_the_person_confirmed_start_fresh(
    wizard: Wizard, local_app_data: Path
) -> None:
    _at_location(wizard)
    wizard.keys.set_key("ab" * 32)
    wizard.ctx.replace_old_key = True
    assert wizard.client.post("/setup/location/next").status_code == 204
    assert wizard.keys.get_key() != "ab" * 32


def test_next_is_a_no_op_for_the_database_when_a_retry_finds_it_made(
    wizard: Wizard, local_app_data: Path
) -> None:
    _at_location(wizard)
    wizard.client.post("/setup/location/next")
    key = wizard.keys.get_key()
    wizard.ctx.store.set_step(Step.LOCATION)
    assert wizard.client.post("/setup/location/next").status_code == 204
    assert wizard.keys.get_key() == key
