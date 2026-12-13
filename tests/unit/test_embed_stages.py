import asyncio
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
from conftest import FakeKeyStore, make_jpeg

from pixelpal.db.connection import open_encrypted
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.ingest.jobs import enqueue
from pixelpal.ingest.scanner import scan_folders
from pixelpal.ingest.stages import EmbedImgStage, EmbedTxtStage, ExifStage, OcrStage
from pixelpal.ingest.workers import StageReport, run_stage
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.perception.ocr import FakeOcrEngine

NOW = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)
HMAC_KEY = b"test-hmac-key-not-a-secret"
EMBEDDER = FakeEmbedder()


@pytest.fixture
def db(tmp_path: Path) -> tuple[Path, str]:
    db_path = tmp_path / "data" / "pixelpal.db"
    store = FakeKeyStore()
    init_database(db_path, SQL_DIR / "schema", store)
    assert store.key is not None
    return db_path, store.key


@pytest.fixture
def writer(db: tuple[Path, str]) -> Iterator[Writer]:
    with Writer(*db) as active:
        yield active


def add_photo(tmp_path: Path, writer: Writer, data: bytes) -> None:
    folder = tmp_path / "photos"
    folder.mkdir()
    path = folder / "a.jpg"
    path.write_bytes(data)
    old = NOW.timestamp() - 3600
    os.utime(path, (old, old))
    scan_folders([folder], writer, NOW)


def run(writer: Writer, stage: ExifStage | EmbedImgStage | EmbedTxtStage | OcrStage) -> StageReport:
    return asyncio.run(run_stage(writer, stage, lambda: NOW))  # type: ignore[arg-type]


def rows(db: tuple[Path, str], sql: str) -> list[tuple[object, ...]]:
    conn = open_encrypted(*db)
    try:
        return [tuple(row) for row in conn.execute(sql).fetchall()]
    finally:
        conn.close()


def test_image_vector_stored_with_year_when_embed_img_runs(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    image = make_jpeg(taken="2026:11:14 18:30:05", offset="+05:30")
    add_photo(tmp_path, writer, image)
    run(writer, ExifStage(home_tz="Asia/Kolkata"))

    report = run(writer, EmbedImgStage(embedder=EMBEDDER))

    assert report.done == 1
    assert rows(db, "select taken_year from vec_img_eg2_768") == [(2026,)]
    stored = rows(db, "select embedding from vec_img_eg2_768")[0][0]
    assert isinstance(stored, bytes)
    assert np.allclose(np.frombuffer(stored, dtype=np.float32), EMBEDDER.embed_images([image])[0])


def test_image_vector_year_is_zero_when_time_unknown(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer, make_jpeg())

    run(writer, EmbedImgStage(embedder=EMBEDDER))

    assert rows(db, "select taken_year from vec_img_eg2_768") == [(0,)]


def test_text_job_waits_when_photo_has_no_text(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer, make_jpeg(taken="2026:11:14 18:30:05"))
    stage = EmbedTxtStage(embedder=EMBEDDER)
    writer.submit(
        lambda c: enqueue(
            c,
            c.execute("select content_hash from photos").fetchone()[0],
            stage.name,
            stage.model_id,
            NOW,
        )
    ).result()

    report = run(writer, stage)

    assert (report.done, report.no_file) == (0, 1)
    assert rows(db, "select count(*) from vec_txt_eg2_768") == [(0,)]
    assert rows(db, "select status from jobs where stage = 'embed_txt'") == [("pending",)]


def test_text_vector_stored_when_ocr_stored_text(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    image = make_jpeg(taken="2026:11:14 18:30:05", offset="+05:30")
    add_photo(tmp_path, writer, image)
    run(writer, ExifStage(home_tz="Asia/Kolkata"))
    engine = FakeOcrEngine({image: ["goa", "beach", "chai"]})
    run(writer, OcrStage(engine=engine, hmac_key=HMAC_KEY, min_boxes=3, now=lambda: NOW))

    report = run(writer, EmbedTxtStage(embedder=EMBEDDER))

    assert report.done == 1
    assert rows(db, "select taken_year from vec_txt_eg2_768") == [(2026,)]
    stored = rows(db, "select embedding from vec_txt_eg2_768")[0][0]
    assert isinstance(stored, bytes)
    expected = EMBEDDER.embed_documents(["goa beach chai"])[0]
    assert np.allclose(np.frombuffer(stored, dtype=np.float32), expected)


def test_embed_txt_job_not_queued_when_ocr_found_no_text(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    image = make_jpeg(taken="2026:11:14 18:30:05")
    add_photo(tmp_path, writer, image)
    engine = FakeOcrEngine({image: ["sign"]})

    run(writer, OcrStage(engine=engine, hmac_key=HMAC_KEY, min_boxes=3, now=lambda: NOW))

    assert rows(db, "select count(*) from jobs where stage = 'embed_txt'") == [(0,)]


def test_text_vector_rebuilt_when_text_changes(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    image = make_jpeg(taken="2026:11:14 18:30:05", offset="+05:30")
    add_photo(tmp_path, writer, image)
    run(writer, ExifStage(home_tz="Asia/Kolkata"))
    first = OcrStage(
        engine=FakeOcrEngine({image: ["goa", "beach", "chai"]}),
        hmac_key=HMAC_KEY,
        min_boxes=3,
        now=lambda: NOW,
    )
    run(writer, first)
    run(writer, EmbedTxtStage(embedder=EMBEDDER))
    writer.submit(
        lambda c: c.execute("update jobs set status = 'pending' where stage = 'ocr'")
    ).result()
    second = OcrStage(
        engine=FakeOcrEngine({image: ["train", "ticket", "delhi"]}),
        hmac_key=HMAC_KEY,
        min_boxes=3,
        now=lambda: NOW,
    )
    run(writer, second)

    report = run(writer, EmbedTxtStage(embedder=EMBEDDER))

    assert report.done == 1
    stored = rows(db, "select embedding from vec_txt_eg2_768")
    assert len(stored) == 1  # the old vector is gone
    vector = stored[0][0]
    assert isinstance(vector, bytes)
    expected = EMBEDDER.embed_documents(["train ticket delhi"])[0]
    assert np.allclose(np.frombuffer(vector, dtype=np.float32), expected)


def test_geo_and_camera_stored_when_exif_stage_runs(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    jpeg = make_jpeg(
        taken="2026:11:14 18:30:05",
        gps_lat=((12.0, 30.0, 36.0), "N"),
        gps_lon=((77.0, 15.0, 0.0), "E"),
        make="FakeCam",
        model="FC-1",
    )
    add_photo(tmp_path, writer, jpeg)

    run(writer, ExifStage(home_tz="Asia/Kolkata"))

    assert rows(db, "select gps_lat, gps_lon, camera_make, camera_model from photos") == [
        (12.51, 77.25, "FakeCam", "FC-1")
    ]


def test_exif_stage_requeues_when_version_changes(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer, make_jpeg(taken="2026:11:14 18:30:05"))
    conn = open_encrypted(*db)
    try:  # a library scanned before the bump holds a finished `exif-v1` job
        conn.execute("update jobs set model_id = 'exif-v1', status = 'done' where stage = 'exif'")
        conn.commit()
    finally:
        conn.close()

    scan_folders([tmp_path / "photos"], writer, NOW)

    assert rows(db, "select status from jobs where stage = 'exif' and model_id = 'exif-v2'") == [
        ("pending",)
    ]
