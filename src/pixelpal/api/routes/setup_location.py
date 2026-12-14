"""Wizard page: location (spec 12). The person picks the data folder and the check decides Next."""

import asyncio
import html
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from pixelpal.api.render import templates
from pixelpal.api.setup_common import advance, get_context, guard_step, setup_page
from pixelpal.doctor import MIN_FREE_GB
from pixelpal.setup.context import SetupContext
from pixelpal.setup.location import LocationCheck, check_location
from pixelpal.setup.state import SetupError, Situation, Step, ensure_database

router = APIRouter()

DB_FILE_NAME = "pixelpal.db"
DB_PATH_KEY = "db_path"  # the one setting this page writes; Settings reads it from config.toml
OLD_KEY_MESSAGE = (
    "Setup cannot continue. An earlier setup left a key on this computer. "
    "Go back to the first step to choose what to do."
)
EXISTING_DB_MESSAGE = "A PixelPal database is already in this folder. Choose another folder."


def chosen_folder(ctx: SetupContext) -> Path:
    """The folder `Settings` uses now: the saved choice, a PP_DB_PATH override, or the default.

    One source of truth: the default folder lives in `Settings`, not here.
    """
    return ctx.settings().db_path.parent


def _override_message(ctx: SetupContext, wanted: Path) -> str | None:
    """A computer setting (PP_DB_PATH) wins over the wizard's file. Say so, never hide it."""
    if ctx.settings().db_path == wanted:
        return None
    return (
        "A setting on this computer (PP_DB_PATH) decides where the data goes, "
        "so this choice would be ignored. Remove that setting, or keep the folder shown."
    )


async def _inspect(ctx: SetupContext, folder: Path) -> LocationCheck:
    # Disk probes touch the OS, so they run in a worker thread (spec 12 rule).
    return await asyncio.to_thread(check_location, folder, min_free_gb=MIN_FREE_GB, probe=ctx.disk)


def _refusal(message: str) -> HTMLResponse:
    """A small error line for htmx. Status 422 so the page shows it in the message area."""
    return HTMLResponse(f'<p class="result-line error">{html.escape(message)}</p>', status_code=422)


def _htmx_redirect(redirect: RedirectResponse) -> Response:
    """htmx would follow a 303 and swap the next page's HTML in; HX-Redirect moves the page."""
    return Response(status_code=204, headers={"HX-Redirect": redirect.headers["location"]})


async def _check_fragment(request: Request, ctx: SetupContext) -> HTMLResponse:
    folder = chosen_folder(ctx)
    check = await _inspect(ctx, folder)
    return templates.TemplateResponse(
        request, "setup_location_check.html", {"folder": str(folder), "check": check}
    )


@router.get("/setup/location")
async def location_page(request: Request) -> Response:
    if (redirect := guard_step(request, Step.LOCATION)) is not None:
        return redirect
    ctx = get_context(request)
    folder = chosen_folder(ctx)
    check = await _inspect(ctx, folder)
    return setup_page(
        request, "setup_location.html", Step.LOCATION, folder=str(folder), check=check
    )


@router.post("/setup/location/pick")
async def location_pick(request: Request) -> Response:
    if (redirect := guard_step(request, Step.LOCATION)) is not None:
        return _htmx_redirect(redirect)
    ctx = get_context(request)
    picked = await asyncio.to_thread(ctx.picker.pick, chosen_folder(ctx))
    if picked is not None:
        wanted = picked / DB_FILE_NAME
        ctx.store.update(db_path=str(wanted))
        if (message := _override_message(ctx, wanted)) is not None:
            ctx.store.update(db_path=str(chosen_folder(ctx) / DB_FILE_NAME))
            return _refusal(message)
    return await _check_fragment(request, ctx)


@router.post("/setup/location/next")
async def location_next(request: Request) -> Response:
    if (redirect := guard_step(request, Step.LOCATION)) is not None:
        return _htmx_redirect(redirect)
    ctx = get_context(request)
    folder = chosen_folder(ctx)
    check = await _inspect(ctx, folder)
    if not check.ok:
        return _refusal(" ".join(check.problems))
    db_path = folder / DB_FILE_NAME
    # Saved even when the person kept the default, so the config always holds the folder.
    ctx.store.update(db_path=str(db_path))
    if (message := _override_message(ctx, db_path)) is not None:
        return _refusal(message)
    situation = await asyncio.to_thread(ctx.situation)
    if situation is not Situation.INITIALISED and await asyncio.to_thread(ctx.disk.exists, db_path):
        return _refusal(EXISTING_DB_MESSAGE)  # a database is there, but not ours (no key)
    try:
        await asyncio.to_thread(_create_database, ctx)
    except SetupError:
        # Fixed text: a SetupError holds internal state names, not words for a person.
        return _refusal(OLD_KEY_MESSAGE)
    return _htmx_redirect(advance(request, Step.LOCATION))


def _create_database(ctx: SetupContext) -> None:
    """Make the encrypted database here, so the recovery code (next step) has a key to show.

    A retry after a crash finds the database already made and does nothing.
    """
    ensure_database(ctx.settings(), ctx.key_store, replace_old_key=ctx.replace_old_key)
