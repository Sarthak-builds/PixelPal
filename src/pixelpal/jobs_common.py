"""Requeue a job: shared by `ingest/` and `memory/` (neutral module).

`memory/` must not import `ingest/`, so what both layers need lives here.
"""

from datetime import datetime

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.times import utc_text


def requeue(
    conn: sqlcipher3.Connection, content_hash: str, stage: str, model_id: str, now: datetime
) -> None:
    """Make the job pending again, whatever its status: its input changed, the result is stale."""
    conn.execute(
        load_sql("internal/requeue_job.sql"), (content_hash, stage, model_id, utc_text(now))
    )
