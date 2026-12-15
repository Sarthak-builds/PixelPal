from conftest import Wizard

from pixelpal.setup.state import Step


def test_root_redirects_to_welcome_when_nothing_is_stored(wizard: Wizard) -> None:
    r = wizard.client.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/setup/welcome"


def test_guard_blocks_wizard_when_no_session(wizard: Wizard) -> None:
    wizard.client.cookies.clear()
    assert wizard.client.get("/setup").status_code == 401


def test_post_needs_csrf_when_header_missing(wizard: Wizard) -> None:
    del wizard.client.headers["x-csrf-token"]
    assert wizard.client.post("/setup/anything").status_code == 403


def test_current_step_follows_the_store_when_step_is_saved(wizard: Wizard) -> None:
    wizard.ctx.store.set_step(Step.RECOVERY)
    r = wizard.client.get("/setup", follow_redirects=False)
    assert r.headers["location"] == "/setup/recovery"
