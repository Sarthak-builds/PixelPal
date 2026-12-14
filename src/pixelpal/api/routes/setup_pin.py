"""Wizard page: the PIN (spec 12). The PIN protects the documents; this page makes the database.

The recovery code is not shown here: the next page derives it from the key. Never log or echo the
PIN or the key. A retry after a crash must not reinitialise or replace a saved PIN.
"""

import asyncio
import html
from datetime import datetime

import sqlcipher3
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from pixelpal.api.forms import form_fields
from pixelpal.api.setup_common import advance, get_context, guard_step, setup_page
from pixelpal.db.writer import Writer
from pixelpal.security.keys import get_or_create_hmac_key
from pixelpal.security.pin import (
    PinMismatchError,
    PinParams,
    PinTooShortError,
    check_new_pin,
    pin_is_set,
    set_pin,
)
from pixelpal.setup.context import SetupContext
from pixelpal.setup.state import SetupError, Situation, Step, initialise

router = APIRouter()
ROUTE_TAG = "wizard:pin"  # the audit row says the PIN was set by this page


@router.get("/setup/pin")
async def pin_page(request: Request) -> Response:
    blocked = guard_step(request, Step.PIN)
    if blocked is not None:
        return blocked
    settings = get_context(request).settings()
    return setup_page(request, "setup_pin.html", Step.PIN, min_length=settings.pin_min_length)


@router.post("/setup/pin/save")
async def pin_save(request: Request) -> Response:
    blocked = guard_step(request, Step.PIN)
    if blocked is not None:
        return blocked
    ctx = get_context(request)
    fields = await form_fields(request)
    pin = fields.get("pin", "")
    params = PinParams.from_settings(ctx.settings())
    try:
        check_new_pin(pin, fields.get("again", ""), params)
    except (PinTooShortError, PinMismatchError) as error:
        return _error(str(error), 422)
    try:
        await asyncio.to_thread(_save_pin, ctx, pin, params)
    except SetupError:
        # Fixed text: a SetupError holds internal state names, not words for a person.
        return _error(
            "Setup cannot continue. An earlier setup left data on this computer. "
            "Go back to the first step to choose what to do.",
            409,
        )
    return _after_save(request)


def _save_pin(ctx: SetupContext, pin: str, params: PinParams) -> None:
    """Runs in a worker thread: makes the database if needed, then stores the PIN once."""
    settings = ctx.settings()
    if ctx.situation() is not Situation.INITIALISED:
        # initialise() refuses the cases it must not handle (e.g. a database without a key).
        initialise(settings, ctx.key_store, replace_old_key=ctx.replace_old_key)
    key = ctx.key_store.get_key()
    if key is None:
        raise SetupError("setup stopped: no key")
    hmac_key = get_or_create_hmac_key(ctx.hmac_store)
    now = ctx.clock()
    with Writer(settings.db_path, key) as writer:
        writer.submit(lambda conn: _set_pin_once(conn, pin, now, params, hmac_key)).result()


def _set_pin_once(
    conn: sqlcipher3.Connection,
    pin: str,
    now: datetime,
    params: PinParams,
    hmac_key: bytes,
) -> None:
    # A retry after a crash must keep the PIN that was already saved.
    if not pin_is_set(conn):
        set_pin(conn, pin, now, params=params, hmac_key=hmac_key, route=ROUTE_TAG)


def _after_save(request: Request) -> Response:
    redirect = advance(request, Step.PIN)
    if request.headers.get("HX-Request") != "true":
        return redirect
    # htmx would follow the redirect and swap the next page into this form, so tell it to navigate.
    return Response(status_code=200, headers={"HX-Redirect": redirect.headers["location"]})


def _error(message: str, status: int) -> HTMLResponse:
    return HTMLResponse(
        f'<p class="result-line error">{html.escape(message)}</p>', status_code=status
    )
