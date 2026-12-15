"""Wizard page: done (spec 12). Shows the summary and marks setup as finished."""

import asyncio

import sqlcipher3
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from pixelpal.api.setup_common import get_context, guard_step, setup_page
from pixelpal.db.connection import InvalidKeyError, WrongKeyError, open_encrypted
from pixelpal.db.sql import load_sql
from pixelpal.setup.context import SetupContext
from pixelpal.setup.state import Step

router = APIRouter()


@router.get("/setup/done", response_model=None)
async def done(request: Request) -> HTMLResponse | RedirectResponse:
    # Guard on INDEXING, not DONE: this GET is what moves the stored step from INDEXING to DONE.
    redirect = guard_step(request, Step.INDEXING)
    if redirect is not None:
        return redirect
    ctx = get_context(request)
    if ctx.current_step() is Step.FINISHED:
        return RedirectResponse("/", status_code=303)
    ctx.store.set_step(Step.DONE)
    photo_count = await asyncio.to_thread(_count_photos, ctx)
    return setup_page(
        request,
        "setup_done.html",
        Step.DONE,
        folder_count=len(ctx.settings().source_folders),
        photo_count=photo_count,
    )


@router.post("/setup/done/finish", response_model=None)
async def finish(request: Request) -> Response:
    """Open PixelPal: the wizard is over, so the gateway serves the normal app from now on."""
    redirect = guard_step(request, Step.DONE)
    if redirect is not None:
        return redirect
    get_context(request).store.set_step(Step.FINISHED)
    if request.headers.get("HX-Request"):
        return Response(status_code=204, headers={"HX-Redirect": "/"})
    return RedirectResponse("/", status_code=303)


def _count_photos(ctx: SetupContext) -> int | None:
    """Photos in the database, or None when there is no readable database yet. Counts only."""
    settings = ctx.settings()
    key = ctx.key_store.get_key()
    if key is None or not settings.db_path.exists():
        return None
    try:
        conn = open_encrypted(settings.db_path, key)
    except (WrongKeyError, InvalidKeyError, sqlcipher3.DatabaseError):
        return None
    try:
        row = conn.execute(load_sql("internal/select_photo_total.sql")).fetchone()
    finally:
        conn.close()
    return int(row[0])
