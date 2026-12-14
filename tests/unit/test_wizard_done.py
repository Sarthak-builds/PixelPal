import json
from pathlib import Path

import pytest
from conftest import Wizard

from pixelpal.setup.state import Step


@pytest.fixture(autouse=True)
def photo_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """One photo folder with a distinctive name, so a leak would be easy to spot."""
    folder = tmp_path / "Zebra Wedding 2019"
    monkeypatch.setenv("PP_SOURCE_FOLDERS", json.dumps([str(folder)]))
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "missing" / "pp.db"))
    return folder


def test_done_sets_the_stored_step_and_completes_setup(wizard: Wizard) -> None:
    wizard.ctx.store.set_step(Step.INDEXING)
    r = wizard.client.get("/setup/done")
    assert r.status_code == 200
    assert wizard.ctx.store.step() is Step.DONE


def test_done_page_has_open_button(wizard: Wizard) -> None:
    wizard.ctx.store.set_step(Step.INDEXING)
    r = wizard.client.get("/setup/done")
    assert "Your gallery is ready" in r.text
    assert 'hx-post="/setup/done/finish"' in r.text
    assert "Open PixelPal" in r.text


def test_done_summary_has_no_path(wizard: Wizard, photo_folder: Path) -> None:
    wizard.ctx.store.set_step(Step.INDEXING)
    r = wizard.client.get("/setup/done")
    assert "Photo folders chosen: 1" in r.text
    assert "Zebra" not in r.text
    assert str(photo_folder.parent) not in r.text


def test_page_is_blocked_before_its_step(wizard: Wizard) -> None:
    r = wizard.client.get("/setup/done", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/setup/welcome"
    assert wizard.ctx.current_step() is Step.WELCOME
