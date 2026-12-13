import asyncio
import io
import logging
import os
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from conftest import FakeKeyStore, make_jpeg
from PIL import Image

from pixelpal.config import Settings
from pixelpal.db.connection import open_encrypted
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.ingest.jobs import EXIF_MODEL_ID, STAGE_EXIF, STAGE_PLACES, claim, enqueue
from pixelpal.ingest.scanner import scan_folders
from pixelpal.ingest.stages import ExifStage, ThumbStage
from pixelpal.ingest.workers import SourceFile, run_stage

NOW = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)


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


def add_photo(folder: Path, name: str, content: bytes) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(content)
    old = NOW.timestamp() - 3600
    os.utime(path, (old, old))
    return path


def query(db: tuple[Path, str], sql: str) -> list[tuple[object, ...]]:
    conn = open_encrypted(*db)
    try:
        return [tuple(row) for row in conn.execute(sql).fetchall()]
    finally:
        conn.close()


def test_exif_stage_writes_taken_at_utc_and_time_source_when_job_runs(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    source = tmp_path / "photos"
    add_photo(source, "beach.jpg", make_jpeg(taken="2026:11:14 18:30:05", offset="+05:30"))
    scan_folders([source], writer, NOW)

    report = asyncio.run(run_stage(writer, ExifStage(home_tz="Asia/Kolkata"), lambda: NOW))

    assert report.done == 1
    # 18:30:05 at +05:30 is 13:00:05 UTC (worked by hand, as in the time-resolution tests).
    assert query(db, "select taken_at_utc, time_source, time_confidence from photos") == [
        ("2026-11-14T13:00:05Z", "exif_offset", 1.0)
    ]
    assert query(db, "select status from jobs where stage = 'exif'") == [("done",)]


def test_killed_worker_resumes_without_duplicate_rows(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    source = tmp_path / "photos"
    add_photo(source, "beach.jpg", make_jpeg(taken="2026:11:14 18:30:05", offset="+05:30"))
    scan_folders([source], writer, NOW)
    # A worker takes the job and is killed before it saves anything: the job stays `running`.
    died_at = NOW - timedelta(minutes=30)
    writer.submit(lambda conn: claim(conn, STAGE_EXIF, EXIF_MODEL_ID, 32, died_at)).result()
    assert query(db, "select status from jobs where stage = 'exif'") == [("running",)]

    first = asyncio.run(run_stage(writer, ExifStage(home_tz="Asia/Kolkata"), lambda: NOW))
    second = asyncio.run(run_stage(writer, ExifStage(home_tz="Asia/Kolkata"), lambda: NOW))

    assert (first.done, second.done) == (1, 0)  # finished once, and not again
    assert query(db, "select count(*) from photos") == [(1,)]
    assert query(db, "select count(*) from jobs where stage = 'exif'") == [(1,)]
    assert query(db, "select status from jobs where stage = 'exif'") == [("done",)]


class ExplodingStage:
    """A fake stage that always fails, with the file name inside the error text."""

    name = STAGE_EXIF
    model_id = EXIF_MODEL_ID

    def compute(self, source: SourceFile) -> None:
        raise ValueError(f"cannot read {source.path}")

    def save(self, conn: object, content_hash: str, result: None) -> None:
        raise AssertionError("save must not run when compute fails")


def test_job_gives_up_and_log_has_no_path_when_stage_fails_three_times(
    tmp_path: Path, db: tuple[Path, str], writer: Writer, caplog: pytest.LogCaptureFixture
) -> None:
    source = tmp_path / "private holiday photos"
    add_photo(source, "secret beach.jpg", make_jpeg())
    scan_folders([source], writer, NOW)

    with caplog.at_level(logging.WARNING, logger="pixelpal.worker"):
        runs = [asyncio.run(run_stage(writer, ExplodingStage(), lambda: NOW)) for _ in range(4)]

    assert [(r.retry_later, r.gave_up) for r in runs] == [(1, 0), (1, 0), (0, 1), (0, 0)]
    assert query(db, "select status, attempts from jobs where stage = 'exif'") == [("failed", 3)]
    record = caplog.records[0]
    assert (record.stage, record.error) == (STAGE_EXIF, "ValueError")  # type and stage are logged
    assert len(record.content_hash) == 64  # and the photo's hash
    everything = caplog.text + " ".join(str(v) for r in caplog.records for v in vars(r).values())
    for private in ("secret beach", "private holiday", str(tmp_path)):
        assert private not in everything  # the path is in no field of any record


def test_job_waits_unchanged_when_photo_has_no_present_file(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    source = tmp_path / "photos"
    gone = add_photo(source, "beach.jpg", make_jpeg(taken="2026:11:14 18:30:05"))
    scan_folders([source], writer, NOW)
    gone.unlink()
    scan_folders([source], writer, NOW)  # the file is marked missing

    report = asyncio.run(run_stage(writer, ExifStage(home_tz="Asia/Kolkata"), lambda: NOW))

    assert (report.no_file, report.done) == (1, 0)
    assert query(db, "select status, attempts from jobs where stage = 'exif'") == [
        ("pending", 0)
    ]  # it did not fail


def test_thumb_stage_stores_a_jpeg_without_gps_when_job_runs(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    source = tmp_path / "photos"
    add_photo(
        source,
        "beach.jpg",
        make_jpeg(taken="2026:11:14 18:30:05", gps_date="2026:11:14", gps_time=(13, 0, 5)),
    )
    scan_folders([source], writer, NOW)

    report = asyncio.run(
        run_stage(
            writer,
            ThumbStage(now=lambda: NOW, blur_radius=Settings().thumb_blur_radius),
            lambda: NOW,
        )
    )

    assert report.done == 1
    [(blob,)] = query(db, "select jpeg from thumbnails")
    assert isinstance(blob, bytes)
    assert len(Image.open(io.BytesIO(blob)).getexif()) == 0
    assert query(db, "select status from jobs where stage = 'thumb'") == [("done",)]


def test_source_folder_is_unchanged_when_scan_and_index_run(tmp_path: Path, writer: Writer) -> None:
    source = tmp_path / "photos"
    add_photo(source, "a.jpg", make_jpeg(taken="2026:11:14 18:30:05", offset="+05:30"))
    add_photo(source / "sub", "b.jpg", make_jpeg())
    before = [
        (p.name, p.stat().st_size, p.stat().st_mtime_ns, p.read_bytes())
        for p in sorted(source.rglob("*"))
        if p.is_file()
    ]

    scan_folders([source], writer, NOW)
    asyncio.run(run_stage(writer, ExifStage(home_tz="Asia/Kolkata"), lambda: NOW))
    asyncio.run(
        run_stage(
            writer,
            ThumbStage(now=lambda: NOW, blur_radius=Settings().thumb_blur_radius),
            lambda: NOW,
        )
    )

    after = [
        (p.name, p.stat().st_size, p.stat().st_mtime_ns, p.read_bytes())
        for p in sorted(source.rglob("*"))
        if p.is_file()
    ]
    assert after == before  # same names, sizes, times and bytes: nothing was written


class GpsExplodingStage:
    """A fake stage whose error text carries a coordinate, as a careless stage might write."""

    model_id = "fake-v1"

    def __init__(self, name: str) -> None:
        self.name = name

    def compute(self, source: SourceFile) -> None:
        raise ValueError("bad point lat=18.520430 lon=73.856744")

    def save(self, conn: object, content_hash: str, result: None) -> None:
        raise AssertionError("save must not run when compute fails")


@pytest.mark.parametrize("stage_name", [STAGE_EXIF, STAGE_PLACES])
def test_no_coordinate_in_log_or_job_row_when_stage_error_text_has_gps(
    tmp_path: Path,
    db: tuple[Path, str],
    writer: Writer,
    caplog: pytest.LogCaptureFixture,
    stage_name: str,
) -> None:
    add_photo(tmp_path / "photos", "a.jpg", make_jpeg())
    scan_folders([tmp_path / "photos"], writer, NOW)
    stage = GpsExplodingStage(stage_name)
    conn = open_encrypted(*db)
    try:
        (content_hash,) = conn.execute("select content_hash from photos").fetchone()
        enqueue(conn, content_hash, stage_name, stage.model_id, NOW)
        conn.commit()
    finally:
        conn.close()
    with caplog.at_level(logging.DEBUG):
        for _ in range(3):
            asyncio.run(run_stage(writer, stage, lambda: NOW))

    stored = repr(query(db, "select * from jobs where model_id = 'fake-v1'"))
    fields = ("content_hash", "stage", "error", "exc_text")  # not `created`: a float timestamp
    everything = caplog.text + " ".join(
        str(getattr(r, name, "")) for r in caplog.records for name in fields
    )
    assert caplog.records  # the failure was logged ...
    assert not re.search(r"\d{1,3}\.\d{4,}", everything + stored)  # ... without the point
