import asyncio
import logging
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import sqlcipher3
from conftest import FakeKeyStore

from pixelpal.db.connection import open_encrypted
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR, load_sql
from pixelpal.db.writer import Writer
from pixelpal.ingest.jobs import claim, enqueue
from pixelpal.ingest.workers import SourceFile, run_stage
from pixelpal.times import utc_text

NOW = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)
HASH = "a" * 64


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


def seed_job(writer: Writer, path: Path, status: str = "present") -> None:
    """One file and one pending `fake` job for it."""

    def add(conn: sqlcipher3.Connection) -> None:
        stamp = utc_text(NOW)
        conn.execute(load_sql("internal/upsert_file.sql"), (str(path), HASH, 1, 1, stamp, stamp))
        conn.execute("update files set status = ?", (status,))
        enqueue(conn, HASH, "fake", "fake-v1", NOW)

    writer.submit(add).result()


def jobs(db: tuple[Path, str]) -> list[tuple[object, ...]]:
    conn = open_encrypted(*db)
    try:
        return [tuple(r) for r in conn.execute("select status, attempts from jobs").fetchall()]
    finally:
        conn.close()


class FakeStage:
    name = "fake"
    model_id = "fake-v1"

    def __init__(self) -> None:
        self.saved: list[tuple[str, bytes]] = []

    def compute(self, source: SourceFile) -> bytes:
        return source.data

    def save(self, conn: sqlcipher3.Connection, content_hash: str, result: bytes) -> None:
        self.saved.append((content_hash, result))


class ExplodingStage(FakeStage):
    """A stage that always fails, with the file name inside the error text."""

    def compute(self, source: SourceFile) -> bytes:
        raise ValueError(f"cannot read {source.path}")


def test_stage_saves_file_bytes_and_marks_job_done_when_job_runs(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    path = tmp_path / "notes.txt"
    path.write_bytes(b"hello")
    seed_job(writer, path)
    stage = FakeStage()

    report = asyncio.run(run_stage(writer, stage, lambda: NOW))

    assert report.done == 1
    assert stage.saved == [(HASH, b"hello")]
    assert jobs(db) == [("done", 1)]


def test_stale_running_job_runs_once_when_worker_was_killed(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    path = tmp_path / "notes.txt"
    path.write_bytes(b"hello")
    seed_job(writer, path)
    died_at = NOW - timedelta(minutes=30)
    writer.submit(lambda conn: claim(conn, "fake", "fake-v1", 32, died_at)).result()

    first = asyncio.run(run_stage(writer, FakeStage(), lambda: NOW))
    second = asyncio.run(run_stage(writer, FakeStage(), lambda: NOW))

    assert (first.done, second.done) == (1, 0)


def test_job_gives_up_and_log_has_no_path_when_stage_fails_three_times(
    tmp_path: Path, db: tuple[Path, str], writer: Writer, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "secret salary.txt"
    path.write_bytes(b"x")
    seed_job(writer, path)

    with caplog.at_level(logging.WARNING, logger="pixelpal.worker"):
        runs = [asyncio.run(run_stage(writer, ExplodingStage(), lambda: NOW)) for _ in range(4)]

    assert [(r.retry_later, r.gave_up) for r in runs] == [(1, 0), (1, 0), (0, 1), (0, 0)]
    assert jobs(db) == [("failed", 3)]
    record = caplog.records[0]
    assert (record.stage, record.error, record.content_hash) == ("fake", "ValueError", HASH)
    everything = caplog.text + " ".join(str(v) for r in caplog.records for v in vars(r).values())
    for private in ("secret salary", str(tmp_path)):
        assert private not in everything


def test_job_waits_unchanged_when_content_has_no_present_file(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    seed_job(writer, tmp_path / "gone.txt", status="missing")

    report = asyncio.run(run_stage(writer, FakeStage(), lambda: NOW))

    assert (report.no_file, report.done) == (1, 0)
    assert jobs(db) == [("pending", 0)]
