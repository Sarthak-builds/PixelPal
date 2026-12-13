"""Jobs page: read-only. Counts per stage and state, photo total, free disk (ticket 8.8).

No start or stop controls here: the worker is `pp index`, run from the CLI.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from shutil import disk_usage

import sqlcipher3
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from pixelpal.api.render import page
from pixelpal.api.state import get_state
from pixelpal.db.sql import load_sql
from pixelpal.doctor import MIN_FREE_GB
from pixelpal.jobs_common import (
    STAGE_DOCS,
    STAGE_EMBED_IMG,
    STAGE_EMBED_TXT,
    STAGE_EXIF,
    STAGE_FACES,
    STAGE_OCR,
    STAGE_PLACES,
    STAGE_THUMB,
)

router = APIRouter()
# Stage order of the pipeline, as jobs_common lists it.
STAGES = (
    STAGE_EXIF,
    STAGE_THUMB,
    STAGE_FACES,
    STAGE_OCR,
    STAGE_DOCS,
    STAGE_PLACES,
    STAGE_EMBED_IMG,
    STAGE_EMBED_TXT,
)
_GB = 1024**3


@dataclass(frozen=True)
class StageRow:
    stage: str
    pending: int
    running: int
    done: int
    failed: int
    max_attempts: int


def stage_rows(counts: Sequence[tuple[str, str, int, int]]) -> list[StageRow]:
    """Turn (stage, status, count, max attempts) rows into one row per stage, in pipeline order."""
    by_stage: dict[str, dict[str, int]] = {}
    attempts: dict[str, int] = {}
    for stage, status, count, max_attempts in counts:
        by_stage.setdefault(stage, {})[status] = count
        attempts[stage] = max(attempts.get(stage, 0), max_attempts)
    extra = sorted(stage for stage in by_stage if stage not in STAGES)
    rows: list[StageRow] = []
    for stage in (*STAGES, *extra):
        cells = by_stage.get(stage, {})
        rows.append(
            StageRow(
                stage=stage,
                pending=cells.get("pending", 0),
                running=cells.get("running", 0),
                done=cells.get("done", 0),
                failed=cells.get("failed", 0),
                max_attempts=attempts.get(stage, 0),
            )
        )
    return rows


def _read(conn: sqlcipher3.Connection) -> tuple[list[tuple[str, str, int, int]], int]:
    counts = conn.execute(load_sql("internal/select_job_counts.sql")).fetchall()
    photos = conn.execute(load_sql("internal/select_photo_total.sql")).fetchone()
    return [tuple(row) for row in counts], int(photos[0])


def _free_bytes(db_path: Path) -> int:
    # The drive of the database: its anchor, such as C:\ on Windows.
    return disk_usage(db_path.resolve().anchor).free


@router.get("/jobs", response_class=HTMLResponse)
async def jobs_page(request: Request) -> HTMLResponse:
    state = get_state(request)
    counts, photo_total = await state.run(_read)
    free_gb = _free_bytes(state.settings.db_path) / _GB
    return page(
        request,
        "jobs.html",
        active="/jobs",
        rows=stage_rows(counts),
        photo_total=photo_total,
        free_gb=f"{free_gb:.1f}",
        low_disk=free_gb < MIN_FREE_GB,
        min_free_gb=MIN_FREE_GB,
    )
