"""Fix a wrong face on the People page: move it, make a new person, or unlink it (spec 08).

Corrections go through `memory.people.correct`, the same code as `pp correct`.
"""

import asyncio
import re
from collections.abc import Mapping
from typing import Any

import sqlcipher3
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from pixelpal.api.forms import form_fields
from pixelpal.api.render import templates
from pixelpal.api.state import AppState, get_state
from pixelpal.memory.people import InputError, PersonRow, correct, list_people

router = APIRouter()
_HASH = re.compile(r"[0-9a-f]{64}")
NEW_PERSON = "new"


def _error(request: Request, text: str, status: int = 422) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "people_result.html", {"text": text, "kind": "error"}, status_code=status
    )


def _face(fields: Mapping[str, str]) -> tuple[str, int]:
    """The face a form names: a photo id and a face number, both checked."""
    content_hash, index = fields.get("hash", ""), fields.get("index", "")
    if not _HASH.fullmatch(content_hash) or not (index.isascii() and index.isdecimal()):
        raise InputError("That face is not valid.")
    return content_hash, int(index)


def _person(text: str) -> int:
    if not (text.isascii() and text.isdecimal()) or int(text) < 1:
        raise InputError("That person is not valid.")
    return int(text)


def _people(conn: sqlcipher3.Connection) -> list[PersonRow]:
    return list_people(conn, include_hidden=False)


@router.get("/people/face/edit", response_class=HTMLResponse)
async def edit_face(request: Request, hash: str = "", index: str = "", owner: str = "") -> Response:
    """The small editor for one face. Read only: nothing changes until a button is pressed."""
    state: AppState = get_state(request)
    try:
        content_hash, face_index = _face({"hash": hash, "index": index})
        owner_id = _person(owner)
    except InputError as error:
        return _error(request, str(error))
    people = await state.run(_people)
    return templates.TemplateResponse(
        request,
        "people_face_editor.html",
        {"hash": content_hash, "index": face_index, "owner": owner_id, "people": people},
    )


@router.get("/people/face/cancel", response_class=HTMLResponse)
async def cancel_edit() -> Response:
    """Close the editor: an empty panel."""
    return HTMLResponse("")


async def _correct(request: Request, op: str, args: Mapping[str, Any]) -> Response:
    state: AppState = get_state(request)
    try:
        await asyncio.to_thread(
            correct, state.writer, op, relations=state.settings.state_relations, **args
        )
    except InputError as error:
        return _error(request, str(error))
    # The page shows faces grouped by person, so it reloads to show the new groups.
    return Response(status_code=204, headers={"HX-Refresh": "true"})


@router.post("/people/face/move")
async def move_face(request: Request) -> Response:
    fields = await form_fields(request)
    try:
        content_hash, index = _face(fields)
        target = fields.get("person_id", "")
        face = f"{content_hash}:{index}"
        if target == NEW_PERSON:
            return await _correct(request, "split_person", {"faces": [face]})
        return await _correct(request, "assign_face", {"face": face, "person_id": _person(target)})
    except InputError as error:
        return _error(request, str(error))


@router.post("/people/face/unlink")
async def unlink_face(request: Request) -> Response:
    fields = await form_fields(request)
    try:
        content_hash, index = _face(fields)
        args = {"face": f"{content_hash}:{index}", "person_id": _person(fields.get("owner", ""))}
    except InputError as error:
        return _error(request, str(error))
    return await _correct(request, "not_this_person", args)
