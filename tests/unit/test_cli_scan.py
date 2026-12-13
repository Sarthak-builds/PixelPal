import json
import os
from pathlib import Path

import pytest
import typer
from conftest import FakeKeyStore
from typer.testing import CliRunner

from pixelpal.cli import make_app

LONG_AGO = 1_577_836_800  # 1 January 2020: any file this old is stable


def setup_app(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore, folders: list[Path]
) -> tuple[CliRunner, typer.Typer]:
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "data" / "pixelpal.db"))
    monkeypatch.setenv("PP_SOURCE_FOLDERS", json.dumps([str(f) for f in folders]))
    return CliRunner(), make_app(lambda: key_store)


def test_scan_prints_counts_without_paths_when_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    folder = tmp_path / "my private holiday photos"
    folder.mkdir()
    photo = folder / "secret beach.jpg"
    photo.write_bytes(b"pixels")
    os.utime(photo, (LONG_AGO, LONG_AGO))
    runner, app = setup_app(tmp_path, monkeypatch, key_store, [folder])
    runner.invoke(app, ["init"])

    result = runner.invoke(app, ["scan"])

    assert result.exit_code == 0
    assert "1 new photos, 5 jobs added" in result.output
    assert "0 unreadable" in result.output
    assert "0 edited" in result.output
    for private in ("secret beach", "private holiday", str(tmp_path)):
        assert private not in result.output  # counts only, never a path or a file name


def test_scan_refuses_when_no_source_folders_are_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    runner, app = setup_app(tmp_path, monkeypatch, key_store, [])
    runner.invoke(app, ["init"])

    result = runner.invoke(app, ["scan"])

    assert result.exit_code == 1
    assert "PP_SOURCE_FOLDERS" in result.output


def test_scan_refuses_when_database_does_not_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    runner, app = setup_app(tmp_path, monkeypatch, key_store, [tmp_path])

    result = runner.invoke(app, ["scan"])

    assert result.exit_code == 1
    assert "pp init" in result.output
