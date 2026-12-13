from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
import sqlcipher3
from conftest import FakeKeyStore

from pixelpal.db.connection import open_encrypted
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.ingest.jobs import (
    DOCS_MODEL_ID,
    STAGE_DOCS,
    claim,
    count_ready,
    fail,
    finish,
    release,
    requeue,
    reset_stale,
)
from pixelpal.times import utc_text

NOW = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)


@pytest.fixture
def db(tmp_path: Path) -> tuple[Path, str]:
    db_path = tmp_path / "pixelpal.db"
    store = FakeKeyStore()
    init_database(db_path, SQL_DIR / "schema", store)
    assert store.key is not None
    return db_path, store.key


@pytest.fixture
def writer(db: tuple[Path, str]) -> Iterator[Writer]:
    with Writer(*db) as active:
        yield active


def seed_job(
    writer: Writer, content_hash: str, status: str, changed_at: datetime, attempts: int = 0
) -> None:
    """A photo with one `exif` job in the given state, last changed at `changed_at`."""

    def add(conn: sqlcipher3.Connection) -> None:
        conn.execute(
            "insert into photos (content_hash, recorded_at) values (?, ?)", (content_hash, "x")
        )
        conn.execute(
            "insert into jobs (content_hash, stage, model_id, status, attempts, updated_at_utc) "
            "values (?, 'exif', 'exif-v1', ?, ?, ?)",
            (content_hash, status, attempts, utc_text(changed_at)),
        )

    writer.submit(add).result()


def job_status(db: tuple[Path, str], content_hash: str) -> str:
    conn = open_encrypted(*db)
    try:
        return str(
            conn.execute(
                "select status from jobs where content_hash = ?", (content_hash,)
            ).fetchone()[0]
        )
    finally:
        conn.close()


def job_attempts(db: tuple[Path, str], content_hash: str) -> int:
    conn = open_encrypted(*db)
    try:
        sql = "select attempts from jobs where content_hash = ?"
        return int(conn.execute(sql, (content_hash,)).fetchone()[0])
    finally:
        conn.close()


def test_running_job_resets_to_pending_when_older_than_ten_minutes(
    db: tuple[Path, str], writer: Writer
) -> None:
    seed_job(writer, "old", "running", NOW - timedelta(minutes=11))

    resets = writer.submit(lambda conn: reset_stale(conn, NOW)).result()

    assert resets == 1
    assert job_status(db, "old") == "pending"


def test_running_job_stays_running_when_younger_than_ten_minutes(
    db: tuple[Path, str], writer: Writer
) -> None:
    seed_job(writer, "young", "running", NOW - timedelta(minutes=5))

    resets = writer.submit(lambda conn: reset_stale(conn, NOW)).result()

    assert resets == 0  # a worker that is still alive may own this job
    assert job_status(db, "young") == "running"


def test_claim_marks_job_running_and_counts_attempt_when_job_is_pending(
    db: tuple[Path, str], writer: Writer
) -> None:
    seed_job(writer, "a", "pending", NOW - timedelta(hours=1))
    seed_job(writer, "b", "pending", NOW - timedelta(hours=1))

    jobs = writer.submit(lambda conn: claim(conn, "exif", "exif-v1", 1, NOW)).result()

    assert [(job.content_hash, job.attempts) for job in jobs] == [("a", 1)]
    assert (job_status(db, "a"), job_status(db, "b")) == ("running", "pending")


def test_claim_returns_nothing_when_no_job_is_pending(writer: Writer) -> None:
    seed_job(writer, "a", "done", NOW - timedelta(hours=1))
    seed_job(writer, "b", "failed", NOW - timedelta(hours=1))

    assert writer.submit(lambda conn: claim(conn, "exif", "exif-v1", 32, NOW)).result() == []


def test_finish_marks_job_done_when_it_was_claimed(db: tuple[Path, str], writer: Writer) -> None:
    seed_job(writer, "a", "pending", NOW - timedelta(hours=1))
    (job,) = writer.submit(lambda conn: claim(conn, "exif", "exif-v1", 1, NOW)).result()

    writer.submit(lambda conn: finish(conn, job, NOW)).result()

    assert job_status(db, "a") == "done"


def test_failed_job_returns_to_pending_when_attempts_are_left(
    db: tuple[Path, str], writer: Writer
) -> None:
    seed_job(writer, "a", "pending", NOW - timedelta(hours=1))
    (job,) = writer.submit(lambda conn: claim(conn, "exif", "exif-v1", 1, NOW)).result()

    outcome = writer.submit(lambda conn: fail(conn, job, NOW)).result()

    assert outcome == "pending"
    assert (job_status(db, "a"), job_attempts(db, "a")) == ("pending", 1)


def test_job_stays_failed_when_the_third_attempt_fails(
    db: tuple[Path, str], writer: Writer
) -> None:
    seed_job(writer, "a", "pending", NOW - timedelta(hours=1), attempts=2)  # two tries are used
    (job,) = writer.submit(lambda conn: claim(conn, "exif", "exif-v1", 1, NOW)).result()

    outcome = writer.submit(lambda conn: fail(conn, job, NOW)).result()

    assert (outcome, job_status(db, "a")) == ("failed", "failed")
    assert (
        writer.submit(lambda conn: claim(conn, "exif", "exif-v1", 32, NOW)).result() == []
    )  # never again


def test_released_job_keeps_its_attempt_count_when_no_file_is_present(
    db: tuple[Path, str], writer: Writer
) -> None:
    seed_job(writer, "a", "pending", NOW - timedelta(hours=1))
    (job,) = writer.submit(lambda conn: claim(conn, "exif", "exif-v1", 1, NOW)).result()

    writer.submit(lambda conn: release(conn, job, NOW)).result()

    assert (job_status(db, "a"), job_attempts(db, "a")) == ("pending", 0)  # it did not fail


def test_count_ready_counts_pending_jobs_for_a_plain_stage(writer: Writer) -> None:
    seed_job(writer, "a" * 64, "pending", NOW)
    seed_job(writer, "b" * 64, "done", NOW)

    assert writer.submit(lambda c: count_ready(c, "exif", "exif-v1")).result() == 1


def test_count_ready_skips_docs_jobs_without_text_or_image_vector(writer: Writer) -> None:
    def add(conn: sqlcipher3.Connection) -> None:
        for content_hash in ("a" * 64, "b" * 64, "c" * 64):
            conn.execute(
                "insert into photos (content_hash, recorded_at) values (?, ?)", (content_hash, "x")
            )
            requeue(conn, content_hash, STAGE_DOCS, DOCS_MODEL_ID, NOW)
        for content_hash in ("a" * 64, "b" * 64):  # a and b have text, only a has the vector
            conn.execute(
                "insert into photo_text (content_hash, text_masked, language, engine, model_id,"
                " recorded_at) values (?, 'x', 'en', 'fake', 'm', 'x')",
                (content_hash,),
            )
        conn.execute(
            "insert into vec_img_eg2_768 (content_hash, taken_year, embedding) values (?, 0, ?)",
            ("a" * 64, np.zeros(768, dtype=np.float32).tobytes()),
        )

    writer.submit(add).result()

    assert writer.submit(lambda c: count_ready(c, STAGE_DOCS, DOCS_MODEL_ID)).result() == 1
