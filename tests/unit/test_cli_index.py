import json
import os
from pathlib import Path

import pytest
import typer
from conftest import FakeKeyStore, make_jpeg
from typer.testing import CliRunner

from pixelpal.cli import make_app
from pixelpal.db.connection import open_encrypted
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.perception.faces import FakeFaceEngine
from pixelpal.perception.ocr import FakeOcrEngine

LONG_AGO = 1_577_836_800  # 1 January 2020: any file this old is stable


def setup_app(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore, folder: Path
) -> tuple[CliRunner, typer.Typer]:
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "data" / "pixelpal.db"))
    monkeypatch.setenv("PP_SOURCE_FOLDERS", json.dumps([str(folder)]))
    app = make_app(
        lambda: key_store,
        text_embedder_factory=lambda: FakeEmbedder(),
        image_embedder_factory=lambda: FakeEmbedder(),
        face_engine_factory=lambda: FakeFaceEngine({}),
        ocr_engine_factory=lambda: FakeOcrEngine({}),
        hmac_store_factory=lambda: FakeKeyStore(),
    )
    return CliRunner(), app


def test_index_fills_photo_time_and_prints_counts_when_jobs_are_pending(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    folder = tmp_path / "my private holiday photos"
    folder.mkdir()
    photo = folder / "secret beach.jpg"
    photo.write_bytes(make_jpeg(taken="2026:11:14 18:30:05", offset="+05:30"))
    os.utime(photo, (LONG_AGO, LONG_AGO))
    runner, app = setup_app(tmp_path, monkeypatch, key_store, folder)
    runner.invoke(app, ["init"])
    runner.invoke(app, ["scan"])

    result = runner.invoke(app, ["index"])

    assert result.exit_code == 0
    assert "5 done" in result.output  # exif, thumb, embed_img, faces, ocr
    for private in ("secret beach", "private holiday", str(tmp_path)):
        assert private not in result.output  # counts only
    assert key_store.key is not None
    conn = open_encrypted(tmp_path / "data" / "pixelpal.db", key_store.key)
    try:
        assert conn.execute("select taken_at_utc, time_source from photos").fetchall() == [
            ("2026-11-14T13:00:05Z", "exif_offset")
        ]
    finally:
        conn.close()


def test_index_refuses_when_database_does_not_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    runner, app = setup_app(tmp_path, monkeypatch, key_store, tmp_path)

    result = runner.invoke(app, ["index"])

    assert result.exit_code == 1
    assert "pp init" in result.output
