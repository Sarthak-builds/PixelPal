"""Hard forget in the UI (ADR 0015, ADR 0013): PIN, dry run, typed word, run, sweep, warning."""

import asyncio
from html import escape
from typing import Any

import sqlcipher3
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from pixelpal.api.forms import form_fields
from pixelpal.api.pin import PIN_ERRORS, check_pin
from pixelpal.api.render import page
from pixelpal.api.state import get_state
from pixelpal.db.backup import list_backups
from pixelpal.memory.forget import compact, physical_sweep
from pixelpal.memory.forget_target import KINDS, forget_target, preview, sweep_needles
from pixelpal.memory.people import InputError

router = APIRouter()


def _fragment(request: Request, template: str, status: int = 200, **ctx: Any) -> HTMLResponse:
    response = page(request, template, **ctx)
    response.status_code = status
    return response


def _error(text: str, status: int) -> HTMLResponse:
    return HTMLResponse(f'<p class="result-line error">{escape(text)}</p>', status_code=status)


@router.get("/forget")
async def forget_page(request: Request) -> HTMLResponse:
    return page(request, "forget.html", active="/forget", kinds=KINDS)


@router.post("/forget/preview")
async def forget_preview(request: Request) -> Response:
    state = get_state(request)
    f = await form_fields(request)
    kind, target = f.get("kind", ""), f.get("target", "")
    if kind not in KINDS:
        return _error("Choose photo, person, or document.", 422)
    outcome = await check_pin(state, f.get("pin", ""), "web:forget-preview")
    if outcome != "ok":
        return _error(*PIN_ERRORS[outcome])

    def work(conn: sqlcipher3.Connection) -> dict[str, int]:
        return preview(conn, kind, target)

    try:
        counts = await state.run(work)
    except InputError as error:
        return _error(str(error), 422)
    return _fragment(
        request, "forget_confirm.html", kind=kind, target=target, counts=counts,
        word=state.settings.forget_confirm_word,
    )  # fmt: skip


@router.post("/forget/run")
async def forget_run(request: Request) -> Response:
    state = get_state(request)
    f = await form_fields(request)
    kind, target = f.get("kind", ""), f.get("target", "")
    if kind not in KINDS:
        return _error("Choose photo, person, or document.", 422)
    if f.get("confirm", "") != state.settings.forget_confirm_word:
        return _error(f'Type "{state.settings.forget_confirm_word}" to confirm.', 422)
    outcome = await check_pin(state, f.get("pin", ""), "web:forget")
    if outcome != "ok":
        return _error(*PIN_ERRORS[outcome])

    def work(conn: sqlcipher3.Connection) -> list[str]:
        needles = sweep_needles(conn, kind, target)
        forget_target(conn, kind, target, now=state.clock(), hmac_key=state.hmac_key)
        return needles

    try:
        needles = await state.run(work)
    except InputError as error:
        return _error(str(error), 422)
    await asyncio.to_thread(compact, state.writer)
    leaks = await state.run(lambda conn: physical_sweep(conn, needles)) if needles else []
    swept = bool(needles)
    old = [p.name for p in list_backups(state.settings.db_path)]
    return _fragment(request, "forget_done.html", kind=kind, leaks=leaks, swept=swept, backups=old)
