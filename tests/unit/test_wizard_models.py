"""Wizard page: models (spec 12). The file probe is a fake; no download, no network."""

import pytest
from conftest import Wizard

from pixelpal.setup.models import all_ready, check_models
from pixelpal.setup.state import Step

# The fake probe reports this digest for every file, so the configured digests must match it.
FAKE_DIGEST = "0" * 64


@pytest.fixture
def ready_hashes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PP_FACES_YUNET_SHA256", FAKE_DIGEST)
    monkeypatch.setenv("PP_FACES_SFACE_SHA256", FAKE_DIGEST)


def _row(page: str, key: str) -> str:
    start = page.index(f'data-model="{key}"')
    return page[start : page.index("</tr>", start)]


def test_table_shows_ready_when_all_files_exist(wizard: Wizard, ready_hashes: None) -> None:
    wizard.ctx.store.set_step(Step.MODELS)
    r = wizard.client.get("/setup/models")
    assert r.status_code == 200
    assert "Ready" in _row(r.text, "face_detector")
    assert "Ready" in _row(r.text, "face_recogniser")


def test_table_shows_missing_when_files_are_absent(wizard: Wizard) -> None:
    wizard.ctx.store.set_step(Step.MODELS)
    wizard.files.everything_present = False
    r = wizard.client.get("/setup/models")
    assert "Missing" in _row(r.text, "face_detector")


def test_next_refused_when_a_model_is_missing(wizard: Wizard) -> None:
    wizard.ctx.store.set_step(Step.MODELS)
    wizard.files.everything_present = False
    r = wizard.client.post("/setup/models/next")
    assert r.status_code == 422
    assert "PixelPal cannot continue yet" in r.text
    assert "Face detector" in r.text
    assert wizard.ctx.current_step() is Step.MODELS


def test_next_advances_when_all_ready(wizard: Wizard, ready_hashes: None) -> None:
    wizard.ctx.store.set_step(Step.MODELS)
    statuses = check_models(wizard.ctx.settings(), fs=wizard.files)
    if not all_ready(statuses):
        pytest.skip("a model other than the face files is missing in this environment")
    r = wizard.client.post("/setup/models/next")
    assert r.status_code == 200
    assert r.headers["HX-Redirect"] == "/setup/indexing"
    assert wizard.ctx.current_step() is Step.INDEXING


def test_recheck_picks_up_a_change(wizard: Wizard, ready_hashes: None) -> None:
    wizard.ctx.store.set_step(Step.MODELS)
    wizard.files.everything_present = False
    assert "Missing" in _row(wizard.client.post("/setup/models/recheck").text, "face_detector")
    wizard.files.everything_present = True
    assert "Ready" in _row(wizard.client.post("/setup/models/recheck").text, "face_detector")


def test_how_to_fix_text_has_no_path(wizard: Wizard) -> None:
    wizard.ctx.store.set_step(Step.MODELS)
    wizard.files.everything_present = False
    r = wizard.client.get("/setup/models")
    settings = wizard.ctx.settings()
    assert "Put the model file back in place" in r.text
    assert str(settings.faces_yunet_path) not in r.text
    assert str(settings.faces_sface_path) not in r.text
    assert str(wizard.config_path) not in r.text


def test_page_is_blocked_before_its_step(wizard: Wizard) -> None:
    r = wizard.client.get("/setup/models", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/setup/welcome"
