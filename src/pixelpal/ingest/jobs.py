"""The job table: one row per (photo, stage, model). Enqueueing twice does nothing (ADR 0010)."""

from dataclasses import dataclass
from datetime import datetime, timedelta

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.jobs_common import (
    DOCS_MODEL_ID,
    EMBED_MODEL_ID,
    EXIF_MODEL_ID,
    FACES_MODEL_ID,
    OCR_MODEL_ID,
    PLACES_MODEL_ID,
    STAGE_DOCS,
    STAGE_EMBED_IMG,
    STAGE_EMBED_TXT,
    STAGE_EXIF,
    STAGE_FACES,
    STAGE_OCR,
    STAGE_PLACES,
    STAGE_THUMB,
    THUMB_MODEL_ID,
    requeue,
)
from pixelpal.times import utc_text

__all__ = [
    "STAGE_EXIF",
    "EXIF_MODEL_ID",
    "STAGE_THUMB",
    "THUMB_MODEL_ID",
    "STAGE_FACES",
    "FACES_MODEL_ID",
    "STAGE_OCR",
    "OCR_MODEL_ID",
    "STAGE_DOCS",
    "DOCS_MODEL_ID",
    "STAGE_PLACES",
    "PLACES_MODEL_ID",
    "STAGE_EMBED_IMG",
    "STAGE_EMBED_TXT",
    "EMBED_MODEL_ID",
    "requeue",
]

STALE_AFTER = timedelta(minutes=10)  # start value (ADR 0010)
MAX_ATTEMPTS = 3  # ADR 0010: after 3 failed attempts a job stays failed


def enqueue(
    conn: sqlcipher3.Connection, content_hash: str, stage: str, model_id: str, now: datetime
) -> bool:
    """Add a pending job. Returns True when a new row was added, False when it already existed."""
    cursor = conn.execute(
        load_sql("internal/enqueue_job.sql"), (content_hash, stage, model_id, utc_text(now))
    )
    return cursor.rowcount == 1


# A stage whose jobs may wait for input counts only the jobs that can run now.
_READY_COUNT_SQL = {STAGE_DOCS: "internal/count_ready_doc_jobs.sql"}


def count_ready(conn: sqlcipher3.Connection, stage: str, model_id: str) -> int:
    """Pending jobs of a stage that can run now. A job that waits for input is not counted."""
    sql = _READY_COUNT_SQL.get(stage, "internal/count_pending_jobs.sql")
    return int(conn.execute(load_sql(sql), (stage, model_id)).fetchone()[0])


def reset_stale(conn: sqlcipher3.Connection, now: datetime) -> int:
    """Put jobs stuck in `running` back to `pending`. Returns how many were reset."""
    cursor = conn.execute(
        load_sql("internal/reset_stale_jobs.sql"), (utc_text(now), utc_text(now - STALE_AFTER))
    )
    return cursor.rowcount


@dataclass(frozen=True)
class Job:
    content_hash: str
    stage: str
    model_id: str
    attempts: int  # how many times this job has been taken, this one included


def claim(
    conn: sqlcipher3.Connection,
    stage: str,
    model_id: str,
    limit: int,
    now: datetime,
    after: str = "",
) -> list[Job]:
    """Take up to `limit` pending jobs of a stage and model version, in hash order.

    They become `running`, one attempt more. `after` skips every hash up to it, so a job that
    went back to `pending` in this run is not taken again in the same run.
    """
    sql = load_sql("internal/select_pending_jobs.sql")
    rows = conn.execute(sql, (stage, model_id, after, limit)).fetchall()
    jobs = [Job(row[0], row[1], row[2], row[3] + 1) for row in rows]
    for job in jobs:
        _set_status(conn, job, "running", job.attempts, now)
    return jobs


def finish(conn: sqlcipher3.Connection, job: Job, now: datetime) -> None:
    _set_status(conn, job, "done", job.attempts, now)


def fail(conn: sqlcipher3.Connection, job: Job, now: datetime) -> str:
    """Record a failed attempt. Returns the new status: `pending` (retry) or `failed` (give up)."""
    status = "failed" if job.attempts >= MAX_ATTEMPTS else "pending"
    _set_status(conn, job, status, job.attempts, now)
    return status


def release(conn: sqlcipher3.Connection, job: Job, now: datetime) -> None:
    """Give a claimed job back without counting the attempt: the job did not fail."""
    _set_status(conn, job, "pending", job.attempts - 1, now)


def _set_status(
    conn: sqlcipher3.Connection, job: Job, status: str, attempts: int, now: datetime
) -> None:
    conn.execute(
        load_sql("internal/set_job_status.sql"),
        (status, attempts, utc_text(now), job.content_hash, job.stage, job.model_id),
    )
