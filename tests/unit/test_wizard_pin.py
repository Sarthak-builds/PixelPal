from pathlib import Path

from conftest import Wizard

from pixelpal.db.connection import open_encrypted
from pixelpal.security.pin import pin_is_set
from pixelpal.setup.state import Step

GOOD = "tulip-42"
SHORT = "p1n"
OLD_KEY = "ab" * 32


def _point_at_fresh_database(wizard: Wizard, tmp_path: Path) -> Path:
    db_path = tmp_path / "data" / "pixelpal.db"
    wizard.ctx.store.update(db_path=str(db_path))
    wizard.ctx.store.set_step(Step.PIN)
    return db_path


def test_pin_saves_and_creates_database_when_fresh(wizard: Wizard, tmp_path: Path) -> None:
    db_path = _point_at_fresh_database(wizard, tmp_path)
    wizard.client.post("/setup/pin/save", data={"pin": GOOD, "again": GOOD})
    assert db_path.exists()
    assert wizard.keys.key is not None
    conn = open_encrypted(db_path, wizard.keys.key)
    try:
        assert pin_is_set(conn)
    finally:
        conn.close()


def test_short_pin_is_refused_with_plain_message_when_too_short(
    wizard: Wizard, tmp_path: Path
) -> None:
    db_path = _point_at_fresh_database(wizard, tmp_path)
    r = wizard.client.post("/setup/pin/save", data={"pin": SHORT, "again": SHORT})
    assert r.status_code == 422
    assert "at least 6 characters" in r.text
    assert not db_path.exists()


def test_mismatched_pin_is_refused_when_entries_differ(wizard: Wizard, tmp_path: Path) -> None:
    db_path = _point_at_fresh_database(wizard, tmp_path)
    r = wizard.client.post("/setup/pin/save", data={"pin": GOOD, "again": GOOD + "x"})
    assert r.status_code == 422
    assert "not the same" in r.text
    assert not db_path.exists()


def test_response_never_holds_the_pin_when_saved(wizard: Wizard, tmp_path: Path) -> None:
    _point_at_fresh_database(wizard, tmp_path)
    r = wizard.client.post("/setup/pin/save", data={"pin": GOOD, "again": GOOD})
    assert GOOD not in r.text
    assert GOOD not in str(r.headers)


def test_old_key_without_flag_is_refused_and_key_kept_when_no_database(
    wizard: Wizard, tmp_path: Path
) -> None:
    db_path = _point_at_fresh_database(wizard, tmp_path)
    wizard.keys.key = OLD_KEY
    r = wizard.client.post("/setup/pin/save", data={"pin": GOOD, "again": GOOD})
    assert r.status_code == 409
    assert "Setup cannot continue" in r.text
    assert wizard.keys.key == OLD_KEY
    assert not db_path.exists()


def test_old_key_replaced_when_flag_is_set(wizard: Wizard, tmp_path: Path) -> None:
    db_path = _point_at_fresh_database(wizard, tmp_path)
    wizard.keys.key = OLD_KEY
    wizard.ctx.replace_old_key = True
    r = wizard.client.post(
        "/setup/pin/save", data={"pin": GOOD, "again": GOOD}, follow_redirects=False
    )
    assert r.status_code == 303
    assert wizard.keys.key != OLD_KEY
    assert db_path.exists()


def test_retry_after_crash_does_not_reinitialise(wizard: Wizard, tmp_path: Path) -> None:
    _point_at_fresh_database(wizard, tmp_path)
    wizard.client.post("/setup/pin/save", data={"pin": GOOD, "again": GOOD})
    first_key = wizard.keys.key
    # A crash after the database was made leaves the step on PIN: simulate that.
    wizard.ctx.store.set_step(Step.PIN)
    r = wizard.client.post(
        "/setup/pin/save", data={"pin": GOOD, "again": GOOD}, follow_redirects=False
    )
    assert r.status_code == 303
    assert wizard.keys.key == first_key


def test_page_is_blocked_before_its_step_when_nothing_is_stored(wizard: Wizard) -> None:
    r = wizard.client.get("/setup/pin", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/setup/welcome"


def test_next_page_is_recovery_after_success(wizard: Wizard, tmp_path: Path) -> None:
    _point_at_fresh_database(wizard, tmp_path)
    r = wizard.client.post(
        "/setup/pin/save", data={"pin": GOOD, "again": GOOD}, follow_redirects=False
    )
    assert r.status_code == 303
    assert r.headers["location"] == "/setup/recovery"


def test_htmx_save_asks_browser_to_navigate_when_saved(wizard: Wizard, tmp_path: Path) -> None:
    # htmx would follow a plain redirect and swap the next page into the form: use HX-Redirect.
    _point_at_fresh_database(wizard, tmp_path)
    r = wizard.client.post(
        "/setup/pin/save",
        data={"pin": GOOD, "again": GOOD},
        headers={"HX-Request": "true"},
        follow_redirects=False,
    )
    assert r.status_code == 200
    assert r.headers["HX-Redirect"] == "/setup/recovery"
