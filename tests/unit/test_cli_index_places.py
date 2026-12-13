import json
import logging
import os
import re
from pathlib import Path

import pytest
from conftest import FakeKeyStore, make_jpeg
from scripts.build_reference import build_reference
from typer.testing import CliRunner

from pixelpal.cli import make_app
from pixelpal.db.connection import open_encrypted
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.perception.faces import FakeFaceEngine
from pixelpal.perception.ocr import FakeOcrEngine

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "reference"
LONG_AGO = 1_577_836_800
# A fake photo about 20 m from the fake cafe (see places_fixture.py): 0.5 N, 0.50018 E.
IMAGE = make_jpeg(
    taken="2026:11:14 18:30:05",
    offset="+05:30",
    gps_lat=((0.0, 30.0, 0.0), "N"),
    gps_lon=((0.0, 30.0, 0.648), "E"),
)


# A fake photo with real-looking GPS (Pune, 18.5204 N 73.8567 E), no fake place near it.
PUNE_IMAGE = make_jpeg(
    taken="2026:11:14 18:30:05",
    offset="+05:30",
    gps_lat=((18.0, 31.0, 13.44), "N"),
    gps_lon=((73.0, 51.0, 24.12), "E"),
)
# Any signed decimal with 4 or more fraction digits could be a coordinate.
COORDINATE_TEXT = re.compile(r"-?\d{1,3}\.\d{4,}|\blat\b|\blon\b", re.IGNORECASE)


def prepare(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    key_store: FakeKeyStore,
    *,
    reference: bool,
    image: bytes = IMAGE,
) -> tuple[CliRunner, object]:
    folder = tmp_path / "photos"
    folder.mkdir()
    (folder / "a.jpg").write_bytes(image)
    os.utime(folder / "a.jpg", (LONG_AGO, LONG_AGO))
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "data" / "pixelpal.db"))
    monkeypatch.setenv("PP_SOURCE_FOLDERS", json.dumps([str(folder)]))
    reference_path = tmp_path / "reference.sqlite"
    if reference:
        build_reference(FIXTURES / "geonames_fake.tsv", FIXTURES / "osm_fake.jsonl", reference_path)
    monkeypatch.setenv("PP_PLACES_REFERENCE_PATH", str(reference_path))  # may not exist
    app = make_app(
        lambda: key_store,
        text_embedder_factory=FakeEmbedder,
        image_embedder_factory=FakeEmbedder,
        face_engine_factory=lambda: FakeFaceEngine({}),
        ocr_engine_factory=lambda: FakeOcrEngine({image: ["goa", "beach", "chai"]}),
        hmac_store_factory=lambda: FakeKeyStore(),
    )
    runner = CliRunner()
    runner.invoke(app, ["init"])
    runner.invoke(app, ["scan"])
    return runner, app


def query(tmp_path: Path, key_store: FakeKeyStore, sql: str) -> list[tuple[object, ...]]:
    assert key_store.key is not None
    conn = open_encrypted(tmp_path / "data" / "pixelpal.db", key_store.key)
    try:
        return [tuple(row) for row in conn.execute(sql).fetchall()]
    finally:
        conn.close()


def test_index_stores_place_when_photo_has_gps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    runner, app = prepare(tmp_path, monkeypatch, key_store, reference=True)

    result = runner.invoke(app, ["index"])  # type: ignore[arg-type]

    assert result.exit_code == 0
    assert "8 done" in result.output  # seven old stages and places
    assert query(tmp_path, key_store, "select poi_key, locality from photo_places") == [
        ("node/9003", "Fakeville")
    ]
    assert query(tmp_path, key_store, "select count(*) from place_candidates") == [(3,)]
    assert query(tmp_path, key_store, "select count(*) from places") == [(0,)]


def test_places_stage_pending_when_reference_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    runner, app = prepare(tmp_path, monkeypatch, key_store, reference=False)

    result = runner.invoke(app, ["index"])  # type: ignore[arg-type]

    assert result.exit_code == 0
    assert "7 done" in result.output  # the seven other stages ran: no error, no retry
    assert query(tmp_path, key_store, "select status from jobs where stage = 'places'") == [
        ("pending",)
    ]
    assert query(tmp_path, key_store, "select count(*) from photo_places") == [(0,)]


def test_index_logs_no_coordinate_when_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    key_store: FakeKeyStore,
    capfd: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    runner, app = prepare(tmp_path, monkeypatch, key_store, reference=True)
    caplog.set_level(logging.DEBUG)

    result = runner.invoke(app, ["index"])  # type: ignore[arg-type]

    captured = capfd.readouterr()
    text = "\n".join([result.output, captured.out, captured.err, caplog.text])
    assert not re.search(r"0\.5000|0\.5001|50018|30\.648|\blat\b|\blon\b", text, re.IGNORECASE)


@pytest.mark.parametrize("image", [IMAGE, PUNE_IMAGE], ids=["fake-cafe", "pune"])
def test_full_run_logs_no_coordinate_when_init_scan_index_and_consolidate_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    key_store: FakeKeyStore,
    capfd: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    image: bytes,
) -> None:
    caplog.set_level(logging.DEBUG)
    # prepare() runs init and scan, so they are inside the capture too.
    runner, app = prepare(tmp_path, monkeypatch, key_store, reference=True, image=image)
    outputs = [runner.invoke(app, [command]).output for command in ("index", "consolidate")]  # type: ignore[arg-type]

    captured = capfd.readouterr()
    text = "\n".join([*outputs, captured.out, captured.err, caplog.text])
    assert not COORDINATE_TEXT.search(text)


def test_skip_logged_once_when_reference_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    key_store: FakeKeyStore,
    caplog: pytest.LogCaptureFixture,
) -> None:
    runner, app = prepare(tmp_path, monkeypatch, key_store, reference=False)
    caplog.set_level(logging.INFO)

    runner.invoke(app, ["index"])  # type: ignore[arg-type]

    skips = [r for r in caplog.records if getattr(r, "stage", None) == "places"]
    assert len(skips) == 1
    assert "skipped" in skips[0].getMessage()
    assert skips[0].reason == "places_reference_path"
    assert str(tmp_path) not in caplog.text
