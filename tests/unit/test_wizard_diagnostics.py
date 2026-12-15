import json
from pathlib import Path

import pytest
from conftest import Wizard
from wizard_fakes import FakeFiles

from pixelpal.api.routes.setup_diagnostics import DiagnosticsLeak, assert_clean
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR


@pytest.fixture(autouse=True)
def temp_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Folder names and the user name are distinctive, so a leak is easy to see in the text."""
    folder = tmp_path / "Zebra Wedding 2019"
    monkeypatch.setenv("PP_SOURCE_FOLDERS", json.dumps([str(folder)]))
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "data" / "pp.db"))
    monkeypatch.setenv("USERNAME", "pp-test-user")
    return folder


def _make_database(wizard: Wizard) -> None:
    init_database(wizard.ctx.settings().db_path, SQL_DIR / "schema", wizard.keys)


def test_diagnostics_has_versions_and_counts(wizard: Wizard) -> None:
    _make_database(wizard)
    r = wizard.client.get("/setup/diagnostics")
    assert r.status_code == 200
    assert "pixelpal version: " in r.text
    assert "python version: " in r.text
    assert "setup step: " in r.text
    assert "free space gb: 100.0" in r.text
    assert "jobs exif done: 0" in r.text


def test_diagnostics_has_no_path_or_user_name(wizard: Wizard, temp_paths: Path) -> None:
    r = wizard.client.get("/setup/diagnostics")
    assert r.status_code == 200
    assert 'id="diagnostics"' in r.text
    assert 'data-copy-target="#diagnostics"' in r.text
    assert "Zebra" not in r.text
    assert str(temp_paths.parent) not in r.text
    assert "pp-test-user" not in r.text


def test_diagnostics_marks_missing_models(wizard: Wizard) -> None:
    wizard.files = FakeFiles(everything_present=False)
    wizard.ctx.files = wizard.files
    r = wizard.client.get("/setup/diagnostics")
    assert "model_face_detector: missing" in r.text
    assert "model_face_recogniser: missing" in r.text


def test_diagnostics_includes_worker_state(wizard: Wizard) -> None:
    r = wizard.client.get("/setup/diagnostics")
    assert "worker state: idle" in r.text
    assert "worker exit code: none" in r.text


def test_guard_refuses_text_with_a_path() -> None:
    with pytest.raises(DiagnosticsLeak):
        assert_clean("folder: C:\\Users\\someone\\Photos")


def test_diagnostics_needs_a_session(wizard: Wizard) -> None:
    wizard.client.cookies.clear()
    assert wizard.client.get("/setup/diagnostics").status_code == 401
