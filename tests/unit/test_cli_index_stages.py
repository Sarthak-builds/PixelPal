import json
import os
from collections.abc import Callable
from pathlib import Path

import pytest
from conftest import FakeKeyStore, make_jpeg
from typer.testing import CliRunner

from pixelpal.cli import make_app
from pixelpal.db.connection import open_encrypted
from pixelpal.perception.embedder import Embedder, FakeEmbedder
from pixelpal.perception.faces import DetectedFace, FaceEngine, FakeFaceEngine
from pixelpal.perception.ocr import FakeOcrEngine, OcrEngine

LONG_AGO = 1_577_836_800  # 1 January 2020: any file this old is stable
IMAGE = make_jpeg(taken="2026:11:14 18:30:05", offset="+05:30")
FACE = DetectedFace(4.0, 4.0, 90.0, 90.0, 0.9, ((0.0, 0.0),) * 5)


def not_installed() -> object:
    raise ModuleNotFoundError("torch")


def forbidden() -> object:
    raise AssertionError("a heavy part was built with no jobs for it")


def prepare(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    key_store: FakeKeyStore,
    *,
    with_photo: bool = True,
    image_embedder: Callable[[], Embedder] = FakeEmbedder,
    face_engine: Callable[[], FaceEngine] = lambda: FakeFaceEngine({IMAGE: [FACE]}),
    ocr_engine: Callable[[], OcrEngine] = lambda: FakeOcrEngine({IMAGE: ["goa", "beach", "chai"]}),
    text_embedder: Callable[[], Embedder] = FakeEmbedder,
) -> tuple[CliRunner, object]:
    folder = tmp_path / "photos"
    folder.mkdir()
    if with_photo:
        (folder / "a.jpg").write_bytes(IMAGE)
        os.utime(folder / "a.jpg", (LONG_AGO, LONG_AGO))
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "data" / "pixelpal.db"))
    monkeypatch.setenv("PP_SOURCE_FOLDERS", json.dumps([str(folder)]))
    app = make_app(
        lambda: key_store,
        text_embedder_factory=text_embedder,
        image_embedder_factory=image_embedder,
        face_engine_factory=face_engine,
        ocr_engine_factory=ocr_engine,
        hmac_store_factory=lambda: FakeKeyStore(),
    )
    runner = CliRunner()
    runner.invoke(app, ["init"])
    runner.invoke(app, ["scan"])
    return runner, app


def count(tmp_path: Path, key_store: FakeKeyStore, table: str) -> int:
    assert key_store.key is not None
    conn = open_encrypted(tmp_path / "data" / "pixelpal.db", key_store.key)
    try:
        return int(conn.execute(f"select count(*) from {table}").fetchone()[0])
    finally:
        conn.close()


def test_index_stores_both_vectors_and_text_when_all_parts_are_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    runner, app = prepare(tmp_path, monkeypatch, key_store)

    result = runner.invoke(app, ["index"])  # type: ignore[arg-type]

    assert result.exit_code == 0
    assert "7 done" in result.output  # exif, thumb, embed_img, faces, ocr, docs, embed_txt
    for table in ("vec_img_eg2_768", "faces", "vec_face_sface", "photo_text", "vec_txt_eg2_768"):
        assert count(tmp_path, key_store, table) == 1


def test_index_builds_no_model_when_there_are_no_jobs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    runner, app = prepare(
        tmp_path,
        monkeypatch,
        key_store,
        with_photo=False,
        image_embedder=forbidden,  # type: ignore[arg-type]
        face_engine=forbidden,  # type: ignore[arg-type]
        ocr_engine=forbidden,  # type: ignore[arg-type]
        text_embedder=forbidden,  # type: ignore[arg-type]
    )

    result = runner.invoke(app, ["index"])  # type: ignore[arg-type]

    assert result.exit_code == 0


@pytest.mark.parametrize(
    ("broken", "extra"),
    [("image_embedder", "embed"), ("face_engine", "faces"), ("ocr_engine", "ocr")],
)
def test_index_names_missing_extra_when_part_is_not_installed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    key_store: FakeKeyStore,
    broken: str,
    extra: str,
) -> None:
    runner, app = prepare(tmp_path, monkeypatch, key_store, **{broken: not_installed})  # type: ignore[arg-type]

    result = runner.invoke(app, ["index"])  # type: ignore[arg-type]

    assert result.exit_code == 1
    assert f"--extra {extra}" in result.output


def test_consolidate_prints_counts_only_when_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    runner, app = prepare(tmp_path, monkeypatch, key_store)
    runner.invoke(app, ["index"])  # type: ignore[arg-type]

    result = runner.invoke(app, ["consolidate"])  # type: ignore[arg-type]

    assert result.exit_code == 0
    assert result.output.strip() == (
        "Consolidate done: 0 faces assigned, 1 deferred, 0 merges proposed, "
        "0 low-margin queued, 0 self proposed, 0 episodes, 0 trips, 0 facts."
    )
    assert str(tmp_path) not in result.output


def test_index_runs_consolidate_at_the_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    runner, app = prepare(tmp_path, monkeypatch, key_store)

    result = runner.invoke(app, ["index"])  # type: ignore[arg-type]

    assert "Consolidate done:" in result.output.splitlines()[-1]
