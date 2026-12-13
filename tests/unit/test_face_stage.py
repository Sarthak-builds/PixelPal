import asyncio
import io
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
import sqlcipher3
from conftest import FakeKeyStore, make_jpeg
from PIL import Image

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


def assign(writer: Writer, content_hash: str, face_index: int, source: str) -> None:
    def work(conn: sqlcipher3.Connection) -> None:
        person = conn.execute(
            "insert into persons (visible, origin, recorded_at) values (1, 'model', ?)", (str(NOW),)
        ).lastrowid
        conn.execute(
            "insert into face_assignments (content_hash, face_index, person_id, assign_source,"
            " assigned_at) values (?, ?, ?, ?, ?)",
            (content_hash, face_index, person, source, str(NOW)),
        )
        conn.execute(
            "insert into person_exemplars (person_id, face_key, added_at) values (?, ?, ?)",
            (person, f"{content_hash}:{face_index}", str(NOW)),
        )

    writer.submit(work).result()


def test_user_assignment_stays_when_rerun_finds_the_same_faces(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer)
    content_hash = str(rows(db, "select content_hash from photos")[0][0])
    result = stage().compute(SourceFile(Path("a.jpg"), IMAGE, NOW))
    writer.submit(lambda conn: stage().save(conn, content_hash, result)).result()
    assign(writer, content_hash, 1, "user")

    writer.submit(lambda conn: stage().save(conn, content_hash, result)).result()

    assert rows(db, "select face_index, assign_source from face_assignments") == [(1, "user")]


def test_assignment_is_dropped_when_rerun_no_longer_finds_the_face(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer)
    content_hash = str(rows(db, "select content_hash from photos")[0][0])
    result = stage().compute(SourceFile(Path("a.jpg"), IMAGE, NOW))
    writer.submit(lambda conn: stage().save(conn, content_hash, result)).result()
    assign(writer, content_hash, 0, "model")
    assign(writer, content_hash, 1, "user")

    writer.submit(lambda conn: stage().save(conn, content_hash, result[:1])).result()

    assert rows(db, "select face_index from faces") == [(0,)]
    assert rows(db, "select face_index, assign_source from face_assignments") == [(0, "model")]
    assert rows(db, "select face_key from person_exemplars order by face_key") == [
        (f"{content_hash}:0",)
    ]


def test_stored_crop_has_no_exif_when_source_photo_has_exif(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer)
    asyncio.run(run_stage(writer, stage(), lambda: NOW))

    blobs = rows(db, "select crop_jpeg from faces")

    assert blobs
    for (blob,) in blobs:
        assert isinstance(blob, bytes)
        with Image.open(io.BytesIO(blob)) as crop:
            assert crop.format == "JPEG"
            assert len(crop.getexif()) == 0
