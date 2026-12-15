"""Wizard page: folders (spec 12). The person picks the photo folders the app may read.

The picker and the file write are blocking, so they run in worker threads. Folder paths appear
on this page only.
"""

import asyncio
import html
import os
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from pixelpal.api.forms import form_fields
from pixelpal.api.render import templates
from pixelpal.api.setup_common import advance, get_context, guard_step, setup_page
from pixelpal.setup.state import Step
from pixelpal.setup.suggestions import Suggestion, is_cloud_synced

router = APIRouter()

CANCELLED = "No folder chosen"
DUPLICATE = "That folder is already in the list."
NESTED = "That folder is inside a folder in the list, or contains one. Choose another."
NEED_ONE = "Choose at least one folder"
BAD_INDEX = "That folder is not in the list."
CLOUD_NOTE = (
    "Added. This folder is synced with OneDrive. Photos kept only online are downloaded "
    "when PixelPal reads them."
)


def _key(path: Path) -> Path:
    """Comparison form: absolute and case-folded on Windows, so one folder has one key."""
    return Path(os.path.normcase(str(path.resolve())))


def _is_duplicate(new: Path, existing: list[Path]) -> bool:
    return any(_key(new) == _key(old) for old in existing)


def _is_nested(new: Path, existing: list[Path]) -> bool:
    """True when `new` is inside an existing folder, or an existing folder is inside `new`."""
    new_key = _key(new)
    return any(_key(old) in new_key.parents or new_key in _key(old).parents for old in existing)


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
    chosen = [_key(folder) for folder in _folders(request)]
    return [item for item in get_context(request).suggest() if _key(item.path) not in chosen]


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
    try:
        index = int(fields.get("index", ""))
    except ValueError:
        index = -1
    if not 0 <= index < len(offered):
        return _list_fragment(request, BAD_INDEX, "error")
    return await _add_folder(request, offered[index].path)


async def _add_folder(request: Request, chosen: Path) -> Response:
    existing = await asyncio.to_thread(_folders, request)
    if _is_duplicate(chosen, existing):
        return _list_fragment(request, DUPLICATE, "warn")
    if _is_nested(chosen, existing):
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
    try:
        index = int(fields.get("index", ""))
    except ValueError:
        index = -1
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
