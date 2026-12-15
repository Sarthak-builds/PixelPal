from pathlib import Path

import pytest
from conftest import Wizard

from pixelpal.setup.state import Step, initialise


@pytest.fixture(autouse=True)
def temp_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the database at a temp file so no test touches the real app data folder."""
    db = tmp_path / "pp.db"
    monkeypatch.setenv("PP_DB_PATH", str(db))
    return db


def _make_database_file(wizard: Wizard) -> None:
    db = wizard.ctx.settings().db_path
    db.parent.mkdir(parents=True, exist_ok=True)
    db.write_bytes(b"")


def _make_old_key(wizard: Wizard) -> None:
    wizard.keys.key = "ab" * 32


def test_privacy_promise_is_shown(wizard: Wizard) -> None:
    r = wizard.client.get("/setup/welcome")
    assert r.status_code == 200
    assert "never leave this computer" in r.text
    assert "works offline" in r.text
    assert "kept in Windows" in r.text


def test_get_started_advances_when_fresh(wizard: Wizard) -> None:
    r = wizard.client.post("/setup/welcome/start", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/setup/folders"
    assert wizard.ctx.store.step() is Step.FOLDERS


def test_old_key_stop_shown_when_key_without_database(wizard: Wizard) -> None:
    _make_old_key(wizard)
    r = wizard.client.get("/setup/welcome")
    assert r.status_code == 200
    assert "Restore from a backup" in r.text
    assert "Start fresh and forget the old key" in r.text
    assert "pp recover" in r.text
    assert 'name="confirm"' in r.text and 'name="word"' in r.text


def test_start_fresh_refused_without_the_word(wizard: Wizard) -> None:
    _make_old_key(wizard)
    r = wizard.client.post("/setup/welcome/start-fresh", data={"confirm": "yes", "word": "nope"})
    assert r.status_code == 422
    assert 'class="result-line error"' in r.text
    assert wizard.ctx.replace_old_key is False
    assert wizard.keys.key == "ab" * 32


def test_start_fresh_sets_flag_and_keeps_old_key(wizard: Wizard) -> None:
    _make_old_key(wizard)
    r = wizard.client.post(
        "/setup/welcome/start-fresh",
        data={"confirm": "yes", "word": "fresh"},
        follow_redirects=False,
    )
    assert r.status_code == 303 and r.headers["location"] == "/setup/folders"
    assert wizard.ctx.replace_old_key is True
    assert wizard.keys.key == "ab" * 32


def test_start_fresh_refused_when_no_old_key(wizard: Wizard) -> None:
    r = wizard.client.post("/setup/welcome/start-fresh", data={"confirm": "yes", "word": "fresh"})
    assert r.status_code == 409
    assert wizard.ctx.replace_old_key is False


def test_blocking_message_when_database_without_key(wizard: Wizard) -> None:
    _make_database_file(wizard)
    r = wizard.client.get("/setup/welcome")
    assert r.status_code == 200
    assert "pp recover" in r.text
    assert "Get started" not in r.text


def test_already_set_up_message_when_initialised_by_command_line(wizard: Wizard) -> None:
    initialise(wizard.ctx.settings(), wizard.keys)
    r = wizard.client.get("/setup/welcome")
    assert r.status_code == 200
    assert "PixelPal is already set up" in r.text
    assert 'href="/"' in r.text


def test_redirect_to_stored_step_when_initialised_and_step_saved(wizard: Wizard) -> None:
    initialise(wizard.ctx.settings(), wizard.keys)
    wizard.ctx.store.set_step(Step.RECOVERY)
    r = wizard.client.get("/setup/welcome", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/setup/recovery"


def test_get_started_refused_when_old_key_present(wizard: Wizard) -> None:
    _make_old_key(wizard)
    r = wizard.client.post("/setup/welcome/start", follow_redirects=False)
    assert r.status_code == 409
    assert wizard.ctx.store.step() is None


def test_get_started_sends_hx_redirect_when_request_is_htmx(wizard: Wizard) -> None:
    r = wizard.client.post(
        "/setup/welcome/start", headers={"HX-Request": "true"}, follow_redirects=False
    )
    assert r.status_code == 204
    assert r.headers["HX-Redirect"] == "/setup/folders"
