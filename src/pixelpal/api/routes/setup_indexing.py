"""Wizard page: indexing (spec 12). Start, pause, resume, progress and continue.

The page never shows a path or a photo id: only stage titles and counts reach the template.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from pixelpal.api.render import templates
from pixelpal.api.setup_common import advance, get_context, guard_step, setup_page
from pixelpal.db.connection import open_encrypted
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
from pixelpal.setup.context import SetupContext
from pixelpal.setup.progress import (
    StageProgress,
    format_range,
    overall_fraction,
    read_progress,
    total_estimate,
)
from pixelpal.setup.state import Step
from pixelpal.setup.worker import WorkerController

router = APIRouter()

# Plain-English titles for the stages. The keys are the STAGE_* constants from jobs_common.
STAGE_TITLES: dict[str, str] = {
    STAGE_EXIF: "Reading dates and GPS",
    STAGE_THUMB: "Making thumbnails",
    STAGE_FACES: "Finding faces",
    STAGE_OCR: "Reading text in photos",
    STAGE_DOCS: "Finding documents",
    STAGE_PLACES: "Matching places",
    STAGE_EMBED_IMG: "Understanding photos",
    STAGE_EMBED_TXT: "Understanding text",
}
# Every photo gets one EXIF job, so its counts stand for the photo counts.
PHOTO_STAGE = STAGE_EXIF
START_FAILED = (
    '<p class="result-line error">Processing could not start. '
    "Open the diagnostics page and send me its text.</p>"
)
NOT_FINISHED = (
    '<p class="result-line error">Processing is not finished yet. Wait for it to finish.</p>'
)
NO_STORE = {"Cache-Control": "no-store"}


@dataclass(frozen=True)
class StageRow:
    title: str
    done: int
    total: int


@dataclass(frozen=True)
class Board:
    """Everything the indexing panel shows. Built from one read, so the parts agree."""

    has_database: bool
    stages: tuple[StageRow, ...]
    control: str  # start | pause | resume | retry | continue
    started: bool
    ready: bool
    polling: bool
    estimate: str | None
    failed: int
    pending: int
    percent: int
    photos_done: int
    photos_total: int

    @classmethod
    def build(
        cls,
        *,
        state: str,
        rows: tuple[StageProgress, ...],
        has_database: bool,
        estimate: str | None,
    ) -> "Board":
        pending = sum(row.pending_or_running for row in rows)
        failed = sum(row.failed for row in rows)
        started = state != "idle" or any(row.done or row.failed for row in rows)
        # A worker that ended without an error has done all it can. Jobs still pending then wait
        # for data that does not exist (no places file; no text on a photo): that is by design and
        # must not block the person (spec 12).
        ready = has_database and started and (pending == 0 or state == "finished")
        photo = next((row for row in rows if row.stage == PHOTO_STAGE), None)
        return cls(
            has_database=has_database,
            stages=tuple(StageRow(STAGE_TITLES[r.stage], r.done, r.total) for r in rows),
            control=choose_control(state, started, ready),
            started=started,
            ready=ready,
            polling=state == "running",
            # The time left is only meaningful while the worker runs.
            estimate=estimate if state == "running" else None,
            failed=failed,
            pending=pending,
            percent=round(overall_fraction(rows) * 100),
            photos_done=photo.done if photo else 0,
            photos_total=photo.total if photo else 0,
        )


def choose_control(state: str, started: bool, ready: bool) -> str:
    """Which button the panel shows. Pure, so the rules are read in one place."""
    if state == "running":
        return "pause"
    if state == "failed":
        return "retry"
    if ready:
        return "continue"
    return "resume" if started else "start"


def _read_stages_sync(db_path: Path, key: str) -> tuple[StageProgress, ...]:
    conn = open_encrypted(db_path, key)
    try:
        return tuple(read_progress(conn))
    finally:
        conn.close()


async def _read_stages(ctx: SetupContext) -> tuple[StageProgress, ...] | None:
    """None when there is no database yet (the key or the file is missing)."""
    key = ctx.key_store.get_key()
    settings = ctx.settings()
    if key is None or not settings.db_path.exists():
        return None
    return await asyncio.to_thread(_read_stages_sync, settings.db_path, key)


def _estimate(ctx: SetupContext, rows: tuple[StageProgress, ...]) -> str | None:
    """Record one sample per stage on this poll, then give the time left (or None)."""
    now = ctx.clock().timestamp()
    for row in rows:
        ctx.estimator.record(row.stage, now, row.done)
    remaining = {row.stage: row.pending_or_running for row in rows}
    if sum(remaining.values()) == 0:
        return None
    estimate = total_estimate(ctx.estimator, remaining, now)
    return None if estimate is None else format_range(estimate)


async def _read_board(ctx: SetupContext) -> Board:
    state = ctx.worker.status().state
    rows = await _read_stages(ctx)
    if rows is None:
        return Board.build(state=state, rows=(), has_database=False, estimate=None)
    estimate = _estimate(ctx, rows)
    return Board.build(state=state, rows=rows, has_database=True, estimate=estimate)


def _panel(request: Request, board: Board) -> HTMLResponse:
    response = templates.TemplateResponse(request, "setup_indexing_progress.html", {"board": board})
    response.headers.update(NO_STORE)
    return response


async def _act(request: Request, action: Callable[[WorkerController], None]) -> Response:
    if (redirect := guard_step(request, Step.INDEXING)) is not None:
        return redirect
    ctx = get_context(request)
    try:
        await asyncio.to_thread(action, ctx.worker)
    except OSError:
        # The worker could not start (for example a locked or missing folder). Say it plainly;
        # the exception text can hold a path, so it is not shown.
        return HTMLResponse(START_FAILED, status_code=500, headers=NO_STORE)
    return _panel(request, await _read_board(ctx))


@router.get("/setup/indexing")
async def indexing_page(request: Request) -> Response:
    if (redirect := guard_step(request, Step.INDEXING)) is not None:
        return redirect
    board = await _read_board(get_context(request))
    return setup_page(request, "setup_indexing.html", Step.INDEXING, board=board)


@router.get("/setup/indexing/progress")
async def indexing_progress(request: Request) -> Response:
    if (redirect := guard_step(request, Step.INDEXING)) is not None:
        return redirect
    return _panel(request, await _read_board(get_context(request)))


@router.post("/setup/indexing/start")
async def indexing_start(request: Request) -> Response:
    return await _act(request, WorkerController.start)


@router.post("/setup/indexing/pause")
async def indexing_pause(request: Request) -> Response:
    return await _act(request, WorkerController.pause)


@router.post("/setup/indexing/resume")
async def indexing_resume(request: Request) -> Response:
    return await _act(request, WorkerController.resume)


@router.post("/setup/indexing/next")
async def indexing_next(request: Request) -> Response:
    if (redirect := guard_step(request, Step.INDEXING)) is not None:
        return redirect
    board = await _read_board(get_context(request))
    if not board.ready:
        return HTMLResponse(NOT_FINISHED, status_code=409, headers=NO_STORE)
    response = advance(request, Step.INDEXING)
    if request.headers.get("HX-Request"):
        # htmx would swap the followed redirect into the page; ask it to navigate instead.
        return HTMLResponse("", headers={"HX-Redirect": response.headers["location"]})
    return response
