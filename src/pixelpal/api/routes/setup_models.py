"""Wizard page: models (spec 12). Checks the model files; never downloads anything."""

import asyncio
import html

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from pixelpal.api.render import templates
from pixelpal.api.setup_common import advance, get_context, guard_step, setup_page
from pixelpal.setup.models import ModelStatus, all_ready, check_models
from pixelpal.setup.state import Step

router = APIRouter()
_PAGE = Step.MODELS


def _label(status: ModelStatus) -> str:
    if status.verified is False:
        return "Damaged"
    return "Ready" if status.present else "Missing"


async def _statuses(request: Request) -> list[ModelStatus]:
    ctx = get_context(request)
    # The check reads files, so it runs in a worker thread.
    return await asyncio.to_thread(check_models, ctx.settings(), fs=ctx.files)


def _table(request: Request, statuses: list[ModelStatus]) -> HTMLResponse:
    rows = [(status, _label(status)) for status in statuses]
    response = templates.TemplateResponse(request, "setup_models_table.html", {"rows": rows})
    response.headers["Cache-Control"] = "no-store"
    return response


def _refused(statuses: list[ModelStatus]) -> HTMLResponse:
    # Titles and labels are fixed text, but escape anyway so the fragment stays safe.
    missing = [f"{s.title} ({_label(s).lower()})" for s in statuses if not all_ready([s])]
    text = "PixelPal cannot continue yet. Still not ready: " + ", ".join(missing) + "."
    fragment = f'<p class="result-line error">{html.escape(text)}</p>'
    return HTMLResponse(fragment, status_code=422)


@router.get("/setup/models")
async def models_page(request: Request) -> Response:
    blocked = guard_step(request, _PAGE)
    if blocked is not None:
        return blocked
    statuses = await _statuses(request)
    rows = [(status, _label(status)) for status in statuses]
    return setup_page(request, "setup_models.html", _PAGE, rows=rows)


@router.post("/setup/models/recheck")
async def models_recheck(request: Request) -> Response:
    blocked = guard_step(request, _PAGE)
    if blocked is not None:
        return blocked
    return _table(request, await _statuses(request))


@router.post("/setup/models/next")
async def models_next(request: Request) -> Response:
    blocked = guard_step(request, _PAGE)
    if blocked is not None:
        return blocked
    statuses = await _statuses(request)
    if not all_ready(statuses):
        return _refused(statuses)
    # htmx follows a 303 itself and would swap the next page into the message area,
    # so the success path tells htmx to navigate instead.
    redirect: RedirectResponse = advance(request, _PAGE)
    return Response(status_code=200, headers={"HX-Redirect": str(redirect.headers["location"])})
