"""The job table: one row per (photo, stage, model). Enqueueing twice does nothing (ADR 0010)."""

from datetime import datetime

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.times import utc_text

STAGE_EXIF = "exif"
EXIF_MODEL_ID = "exif-v1"  # not a model: the version of our own EXIF code


def enqueue(
    conn: sqlcipher3.Connection, content_hash: str, stage: str, model_id: str, now: datetime
) -> bool:
    """Add a pending job. Returns True when a new row was added, False when it already existed."""
    cursor = conn.execute(
        load_sql("internal/enqueue_job.sql"), (content_hash, stage, model_id, utc_text(now))
    )
    return cursor.rowcount == 1
