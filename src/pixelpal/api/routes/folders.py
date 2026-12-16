"""Folders page: add or remove photo folders and scan again, after setup (spec 12).

Folder paths appear on this page only. The browser sends a list position, never a path. The
rules for duplicates and nested folders are shared with the wizard (`setup/folders.py`).
"""

import asyncio
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from pixelpal.api.forms import form_fields
from pixelpal.api.render import page, templates
from pixelpal.api.setup_common import get_context
from pixelpal.setup.folders import (
    BAD_INDEX,
    CANCELLED,
    CLOUD_NOTE,
    DUPLICATE,
    NESTED,
    is_duplicate,
    is_nested,
    parse_index,
)
from pixelpal.setup.suggestions import is_cloud_synced

router = APIRouter()

NEED_ONE = "Add a folder first."
SCAN_STARTED = "Scan started. Follow it on the Jobs page."
REMOVE_NOTE = "Removed from the list. Photos already indexed stay; use Forget to delete them."


def _folders(request: Request) -> list[Path]:
    return list(get_context(request).settings().source_folders)


def _fragment(request: Request, message: str = "", css: str = "") -> HTMLResponse:
    body = templates.get_template("folders_list.html").render(
        folders=[str(folder) for folder in _folders(request)], message=message, css=css
    )
    response = HTMLResponse(body)
    response.headers["Cache-Control"] = "no-store"
    return response


def _save(request: Request, folders: list[Path]) -> None:
    get_context(request).store.update(source_folders=[str(folder) for folder in folders])


@router.get("/folders", response_class=HTMLResponse)
async def folders_page(request: Request) -> HTMLResponse:
    folders = await asyncio.to_thread(_folders, request)
    return page(
        request, "folders.html", active="/folders", folders=[str(folder) for folder in folders]
    )


@router.post("/folders/add", response_class=HTMLResponse)
async def add(request: Request) -> HTMLResponse:
    chosen = await asyncio.to_thread(get_context(request).picker.pick)
    if chosen is None:
        return _fragment(request, CANCELLED)
    existing = await asyncio.to_thread(_folders, request)
    if is_duplicate(chosen, existing):
        return _fragment(request, DUPLICATE, "warn")
    if is_nested(chosen, existing):
        return _fragment(request, NESTED, "warn")
    await asyncio.to_thread(_save, request, [*existing, chosen])
    if is_cloud_synced(chosen):
        return _fragment(request, CLOUD_NOTE, "warn")
    return _fragment(request)


@router.post("/folders/remove", response_class=HTMLResponse)
async def remove(request: Request) -> HTMLResponse:
    fields = await form_fields(request)
    existing = await asyncio.to_thread(_folders, request)
    index = parse_index(fields.get("index"))
    if not 0 <= index < len(existing):
        return _fragment(request, BAD_INDEX, "error")
    kept = [folder for position, folder in enumerate(existing) if position != index]
    await asyncio.to_thread(_save, request, kept)
    return _fragment(request, REMOVE_NOTE)


@router.post("/folders/scan", response_class=HTMLResponse)
async def scan(request: Request) -> HTMLResponse:
    if not await asyncio.to_thread(_folders, request):
        return _fragment(request, NEED_ONE, "error")
    await asyncio.to_thread(get_context(request).worker.start)
    return _fragment(request, SCAN_STARTED)
