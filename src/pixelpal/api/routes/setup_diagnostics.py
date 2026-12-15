"""Wizard page: diagnostics (spec 12). Plain text for a helper. Never a path or a secret.

Lines come only from an allow-list of values below. `assert_clean` is the last check before the
text leaves the server: if anything looks like a path, a key, or the Windows user name, the page
refuses instead of showing it.
"""

import asyncio
import importlib.metadata
import os
import platform
import re
from pathlib import Path

import sqlcipher3
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, PlainTextResponse

from pixelpal.api.render import templates
from pixelpal.api.setup_common import get_context
from pixelpal.db.connection import InvalidKeyError, WrongKeyError, open_encrypted
from pixelpal.setup.context import SetupContext
from pixelpal.setup.models import check_models
from pixelpal.setup.progress import StageProgress, read_progress

router = APIRouter()

_GB = 1024**3
_DRIVE_PATH = re.compile(r"[A-Za-z]:[\\/]")
_HEX_KEY_RUN = re.compile(r"[0-9a-fA-F]{64}")
REFUSED = "Diagnostics could not be built safely."


class DiagnosticsLeak(ValueError):
    """The diagnostics text held something that must never be shown or copied."""


def assert_clean(text: str) -> None:
    """Raise DiagnosticsLeak on a backslash, a drive path, a 64-hex key, or the user name."""
    if "\\" in text or _DRIVE_PATH.search(text) or _HEX_KEY_RUN.search(text):
        raise DiagnosticsLeak("path or key pattern found")
    user = os.environ.get("USERNAME")
    if user and user in text:
        raise DiagnosticsLeak("user name found")


@router.get("/setup/diagnostics", response_model=None)
async def diagnostics(request: Request) -> HTMLResponse | PlainTextResponse:
    ctx = get_context(request)
    text = await asyncio.to_thread(build_text, ctx)
    try:
        assert_clean(text)
    except DiagnosticsLeak:
        return PlainTextResponse(REFUSED, status_code=500)
    response = templates.TemplateResponse(
        request,
        "setup_diagnostics.html",
        {"csrf": request.state.csrf, "title": "Diagnostics", "steps": [], "text": text},
    )
    response.headers["Cache-Control"] = "no-store"
    return response


def build_text(ctx: SetupContext) -> str:
    return "\n".join(build_lines(ctx)) + "\n"


def build_lines(ctx: SetupContext) -> list[str]:
    worker = ctx.worker.status()
    exit_code = "none" if worker.exit_code is None else str(worker.exit_code)
    return [
        f"pixelpal version: {_version()}",
        f"python version: {platform.python_version()}",
        f"windows version: {platform.platform()}",
        f"setup step: {ctx.current_step().value}",
        f"situation: {ctx.situation().value}",
        f"free space gb: {_free_gb(ctx):.1f}",
        *_model_lines(ctx),
        f"worker state: {worker.state}",
        f"worker exit code: {exit_code}",
        *_job_lines(ctx),
    ]


def _version() -> str:
    try:
        return importlib.metadata.version("pixelpal")
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def _free_gb(ctx: SetupContext) -> float:
    return ctx.disk.free_bytes(_data_folder(ctx)) / _GB


def _data_folder(ctx: SetupContext) -> Path:
    """The data folder, or its nearest parent that exists yet (the folder may not be made)."""
    folder = ctx.settings().db_path.parent
    for candidate in (folder, *folder.parents):
        if ctx.disk.exists(candidate):
            return candidate
    return folder


def _model_lines(ctx: SetupContext) -> list[str]:
    statuses = check_models(ctx.settings(), fs=ctx.files)
    return [f"model_{s.key}: {_model_state(s.present, s.verified)}" for s in statuses]


def _model_state(present: bool, verified: bool | None) -> str:
    if not present:
        return "missing"
    if verified is False:
        return "damaged"
    return "ready"


def _job_lines(ctx: SetupContext) -> list[str]:
    status, stages = _read_stages(ctx)
    lines = [f"database: {status}"]
    for stage in stages:
        lines.append(f"jobs {stage.stage} done: {stage.done}")
        lines.append(f"jobs {stage.stage} failed: {stage.failed}")
        lines.append(f"jobs {stage.stage} pending: {stage.pending_or_running}")
    return lines


def _read_stages(ctx: SetupContext) -> tuple[str, list[StageProgress]]:
    """Job counts per stage, read-only in intent. Returns a status word and no values."""
    settings = ctx.settings()
    if not settings.db_path.exists():
        return "not created", []
    key = ctx.key_store.get_key()
    if key is None:
        return "no key", []
    try:
        conn = open_encrypted(settings.db_path, key)
    except (WrongKeyError, InvalidKeyError, sqlcipher3.DatabaseError):
        return "key does not match", []
    try:
        stages = read_progress(conn)
    finally:
        conn.close()
    return "ok", stages
