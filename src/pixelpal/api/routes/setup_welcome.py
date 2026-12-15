"""Wizard page: welcome (spec 12). The first page. It stops the wizard from replacing an old key."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from pixelpal.api.forms import form_fields
from pixelpal.api.setup_common import advance, get_context, page_url, setup_page
from pixelpal.setup.state import Situation, Step

router = APIRouter()

REFUSED_FRESH = '<p class="result-line error">Tick the box and type the word fresh to continue.</p>'
NOTHING_TO_START_FRESH = (
    '<p class="result-line error">Nothing to start fresh from. Reload this page.</p>'
)
NOT_FRESH = '<p class="result-line error">Setup has already started. Reload this page.</p>'


@router.get("/setup/welcome", response_model=None)  # a union return type has no response model
async def welcome(request: Request) -> HTMLResponse | RedirectResponse:
    ctx = get_context(request)
    situation = ctx.situation()
    stored = ctx.store.step()
    # A setup made by the command line has no wizard step. A stored step means the wizard ran.
    if situation is Situation.INITIALISED and stored is not None:
        return RedirectResponse(page_url(stored), status_code=303)
    return setup_page(request, "setup_welcome.html", Step.WELCOME, situation=situation.value)


@router.post("/setup/welcome/start")
async def start(request: Request) -> Response:
    # Only a fresh machine may start here. Any other state would skip the old-key trap.
    if get_context(request).situation() is not Situation.FRESH:
        return _fragment(NOT_FRESH, 409)
    return _navigate(request, advance(request, Step.WELCOME))


@router.post("/setup/welcome/start-fresh")
async def start_fresh(request: Request) -> Response:
    ctx = get_context(request)
    if ctx.situation() is not Situation.KEY_WITHOUT_DB:
        return _fragment(NOTHING_TO_START_FRESH, 409)
    fields = await form_fields(request)
    # Two checks: a tick box and the typed word. Both stop an accidental click from
    # forgetting a key. The key itself is never touched here; only the flag is set.
    if fields.get("confirm") != "yes" or fields.get("word", "").strip().lower() != "fresh":
        return _fragment(REFUSED_FRESH, 422)
    ctx.replace_old_key = True
    return _navigate(request, advance(request, Step.WELCOME))


def _fragment(html: str, status: int) -> HTMLResponse:
    """A small message for the page's message area. The text is constant, never user input."""
    return HTMLResponse(html, status_code=status)


def _navigate(request: Request, redirect: RedirectResponse) -> Response:
    """htmx follows a 303 and would swap the whole next page into the message area.

    For htmx requests, send HX-Redirect so the browser loads the page itself.
    """
    if request.headers.get("HX-Request"):
        return Response(status_code=204, headers={"HX-Redirect": str(redirect.headers["location"])})
    return redirect
