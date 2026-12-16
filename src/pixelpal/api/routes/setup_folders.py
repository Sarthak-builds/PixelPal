"""Wizard page: folders (spec 12). The person picks the photo folders the app may read.

The picker and the file write are blocking, so they run in worker threads. Folder paths appear
on this page only.
"""

import asyncio
import html
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from pixelpal.api.forms import form_fields
from pixelpal.api.render import templates
from pixelpal.api.setup_common import advance, get_context, guard_step, setup_page
from pixelpal.setup.folders import (
    BAD_INDEX,
    CANCELLED,
    CLOUD_NOTE,
    DUPLICATE,
    NESTED,
    folder_key,
    is_duplicate,
    is_nested,
    parse_index,
)
from pixelpal.setup.state import Step
from pixelpal.setup.suggestions import Suggestion, is_cloud_synced

router = APIRouter()

NEED_ONE = "Choose at least one folder"


def _message(text: str, css: str = "") -> str:
    """Status line, sent out of band so the list swap does not replace it. Empty clears it."""
    body = f'<p class="result-line {css}">{html.escape(text)}</p>' if text else ""
    return (
        f'<div id="setup-message" role="status" aria-live="polite" hx-swap-oob="true">{body}</div>'
    )


def _folders(request: Request) -> list[Path]:
    return list(get_context(request).settings().source_folders)


def _folder_strings(request: Request) -> list[str]:
    return [str(folder) for folder in _folders(request)]


def _offered(request: Request) -> list[Suggestion]:
    """Suggestions not chosen yet. The index the page sends points into THIS list."""
    chosen = [folder_key(folder) for folder in _folders(request)]
    return [item for item in get_context(request).suggest() if folder_key(item.path) not in chosen]


def _list_fragment(request: Request, message: str = "", css: str = "") -> HTMLResponse:
    """The refreshed folder list, plus the status line."""
    body = templates.get_template("setup_folders_list.html").render(
        folders=_folder_strings(request), suggestions=[s.title for s in _offered(request)]
    )
    response = HTMLResponse(body + _message(message, css))
    response.headers["Cache-Control"] = "no-store"
    return response


def _save(request: Request, folders: list[Path]) -> None:
    """Write the list to config.toml. The file is the one source of truth."""
    get_context(request).store.update(source_folders=[str(folder) for folder in folders])


@router.get("/setup/folders")
async def page(request: Request) -> Response:
    redirect = guard_step(request, Step.FOLDERS)
    if redirect is not None:
        return redirect
    folders = await asyncio.to_thread(_folder_strings, request)
    offered = [item.title for item in await asyncio.to_thread(_offered, request)]
    return setup_page(
        request, "setup_folders.html", Step.FOLDERS, folders=folders, suggestions=offered
    )


@router.post("/setup/folders/add")
async def add(request: Request) -> Response:
    redirect = guard_step(request, Step.FOLDERS)
    if redirect is not None:
        return redirect
    chosen = await asyncio.to_thread(get_context(request).picker.pick)
    if chosen is None:
        return _list_fragment(request, CANCELLED)
    return await _add_folder(request, chosen)


@router.post("/setup/folders/add-suggested")
async def add_suggested(request: Request) -> Response:
    """Add a suggested folder by its position in the offered list, never by a path."""
    redirect = guard_step(request, Step.FOLDERS)
    if redirect is not None:
        return redirect
    fields = await form_fields(request)
    offered = await asyncio.to_thread(_offered, request)
    index = parse_index(fields.get("index"))
    if not 0 <= index < len(offered):
        return _list_fragment(request, BAD_INDEX, "error")
    return await _add_folder(request, offered[index].path)


async def _add_folder(request: Request, chosen: Path) -> Response:
    existing = await asyncio.to_thread(_folders, request)
    if is_duplicate(chosen, existing):
        return _list_fragment(request, DUPLICATE, "warn")
    if is_nested(chosen, existing):
        return _list_fragment(request, NESTED, "warn")
    await asyncio.to_thread(_save, request, [*existing, chosen])
    if is_cloud_synced(chosen):
        return _list_fragment(request, CLOUD_NOTE, "warn")
    return _list_fragment(request)


@router.post("/setup/folders/remove")
async def remove(request: Request) -> Response:
    redirect = guard_step(request, Step.FOLDERS)
    if redirect is not None:
        return redirect
    fields = await form_fields(request)
    existing = await asyncio.to_thread(_folders, request)
    index = parse_index(fields.get("index"))
    if not 0 <= index < len(existing):
        return _list_fragment(request, BAD_INDEX, "error")
    kept = [folder for position, folder in enumerate(existing) if position != index]
    await asyncio.to_thread(_save, request, kept)
    return _list_fragment(request)


@router.post("/setup/folders/next")
async def next_step(request: Request) -> Response:
    redirect = guard_step(request, Step.FOLDERS)
    if redirect is not None:
        return redirect
    if not await asyncio.to_thread(_folders, request):
        return HTMLResponse(f'<p class="result-line error">{NEED_ONE}</p>', status_code=422)
    response = advance(request, Step.FOLDERS)
    # htmx follows a redirect and would swap the next page into this one. For htmx, ask for a
    # full page change instead. A plain post keeps the normal redirect.
    if request.headers.get("HX-Request") == "true":
        return Response(status_code=204, headers={"HX-Redirect": response.headers["location"]})
    return response
