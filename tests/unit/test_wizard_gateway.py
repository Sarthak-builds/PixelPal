from pathlib import Path

from conftest import BASE, Wizard
from fastapi.testclient import TestClient

from pixelpal.api.gateway import Gateway, make_main_builder
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.setup.state import Step, initialise


def _gateway(wizard: Wizard) -> tuple[Gateway, TestClient]:
    build = make_main_builder(lambda: wizard.ctx.hmac_store, FakeEmbedder)
    gateway = Gateway(wizard.ctx, build)
    client = TestClient(gateway, base_url=BASE)
    token = wizard.ctx.registry.new_launch_token()
    assert client.get(f"/auth?token={token}", follow_redirects=False).status_code == 303
    client.headers["x-csrf-token"] = wizard.ctx.registry.sessions[client.cookies["pp_session"]]
    return gateway, client


def test_wizard_is_served_when_setup_is_not_complete(wizard: Wizard) -> None:
    gateway, client = _gateway(wizard)
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/setup/welcome"
    gateway.close()


def test_main_app_is_served_when_setup_is_complete(wizard: Wizard, tmp_path: Path) -> None:
    wizard.ctx.store.update(db_path=str(tmp_path / "data" / "pixelpal.db"))
    initialise(wizard.ctx.settings(), wizard.keys)
    wizard.ctx.store.set_step(Step.FINISHED)
    gateway, client = _gateway(wizard)
    r = client.get("/")
    assert r.status_code == 200 and "PixelPal" in r.text
    gateway.close()


def test_session_survives_the_switch_when_setup_completes(wizard: Wizard, tmp_path: Path) -> None:
    gateway, client = _gateway(wizard)
    assert client.get("/setup/welcome").status_code == 200
    wizard.ctx.store.update(db_path=str(tmp_path / "data" / "pixelpal.db"))
    initialise(wizard.ctx.settings(), wizard.keys)
    wizard.ctx.store.set_step(Step.FINISHED)
    assert client.get("/").status_code == 200
    gateway.close()


def test_wizard_stays_when_database_has_no_key(wizard: Wizard, tmp_path: Path) -> None:
    db = tmp_path / "data" / "pixelpal.db"
    wizard.ctx.store.update(db_path=str(db))
    initialise(wizard.ctx.settings(), wizard.keys)
    wizard.keys.key = None
    gateway, client = _gateway(wizard)
    assert client.get("/", follow_redirects=False).status_code == 303
    gateway.close()


def test_done_page_is_served_by_the_wizard_when_continue_was_pressed(
    wizard: Wizard, tmp_path: Path
) -> None:
    """Regression: a stored DONE once switched the gateway early, so /setup/done gave 404."""
    wizard.ctx.store.update(db_path=str(tmp_path / "data" / "pixelpal.db"))
    initialise(wizard.ctx.settings(), wizard.keys)
    wizard.ctx.store.set_step(Step.INDEXING)
    gateway, client = _gateway(wizard)
    assert client.get("/setup/done").status_code == 200
    assert client.get("/setup/done").status_code == 200  # a reload still shows it
    r = client.post("/setup/done/finish", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert client.get("/").status_code == 200  # now the normal app
    assert client.get("/setup/done", follow_redirects=False).status_code == 404
    gateway.close()
