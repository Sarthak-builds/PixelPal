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
from pixelpal.ingest.jobs import FACES_MODEL_ID, STAGE_FACES
from pixelpal.ingest.scanner import scan_folders
from pixelpal.ingest.stages import FaceStage
from pixelpal.ingest.workers import SourceFile, run_stage
from pixelpal.perception.faces import DetectedFace, FaceParams, FakeFaceEngine

NOW = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)
IMAGE = make_jpeg(taken="2026:11:14 18:30:05", offset="+05:30")
LANDMARKS = ((0.0, 0.0),) * 5
PARAMS = FaceParams(score_min=0.7, min_px=40, quality_full_px=80)
ENGINE = FakeFaceEngine(
    {
        IMAGE: [
            DetectedFace(5.0, 6.0, 120.0, 130.0, 0.95, LANDMARKS),
            DetectedFace(200.0, 6.0, 30.0, 32.0, 0.85, LANDMARKS),
        ]
    }
)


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


def add_photo(tmp_path: Path, writer: Writer) -> None:
    folder = tmp_path / "photos"
    folder.mkdir()
    (folder / "a.jpg").write_bytes(IMAGE)
    old = NOW.timestamp() - 3600
    os.utime(folder / "a.jpg", (old, old))
    scan_folders([folder], writer, NOW)


def rows(db: tuple[Path, str], sql: str) -> list[tuple[object, ...]]:
    conn = open_encrypted(*db)
    try:
        return [tuple(row) for row in conn.execute(sql).fetchall()]
    finally:
        conn.close()


def stage() -> FaceStage:
    return FaceStage(detector=ENGINE, embedder=ENGINE, params=PARAMS, now=lambda: NOW)


def test_faces_and_vectors_stored_when_faces_stage_runs(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer)

    report = asyncio.run(run_stage(writer, stage(), lambda: NOW))

    assert report.done == 1
    assert rows(
        db, "select face_index, size_px, clustered, model_id from faces order by face_index"
    ) == [(0, 120, 1, FACES_MODEL_ID), (1, 30, 0, FACES_MODEL_ID)]
    assert rows(db, "select face_key, clustered from vec_face_sface order by face_key") == [
        (f"{rows(db, 'select content_hash from photos')[0][0]}:0", 1),
        (f"{rows(db, 'select content_hash from photos')[0][0]}:1", 0),
    ]
    blob = rows(db, "select embedding from vec_face_sface limit 1")[0][0]
    assert isinstance(blob, bytes)
    assert np.linalg.norm(np.frombuffer(blob, dtype=np.float32)) == pytest.approx(1.0, abs=1e-5)


def test_rerun_keeps_one_row_per_face_when_stage_saves_twice(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer)
    content_hash = str(rows(db, "select content_hash from photos")[0][0])
    result = stage().compute(SourceFile(Path("a.jpg"), IMAGE, NOW))

    for _ in range(2):
        writer.submit(lambda conn: stage().save(conn, content_hash, result)).result()

    assert rows(db, "select count(*) from faces") == [(2,)]
    assert rows(db, "select count(*) from vec_face_sface") == [(2,)]


def test_faces_job_is_queued_when_photo_is_scanned(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer)

    assert rows(db, f"select stage, model_id from jobs where stage = '{STAGE_FACES}'") == [
        (STAGE_FACES, FACES_MODEL_ID)
    ]
