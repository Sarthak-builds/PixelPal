"""People and places page: a counts-only list and HTMX corrections (spec 08, ticket 8.5).

Each write goes through `memory.people.correct`, which checks the input and then appends a
correction row. Bad input raises `InputError`; the page shows it as an error fragment (422).
"""

import asyncio
from collections.abc import Mapping
from typing import Any

import sqlcipher3
from fastapi import APIRouter, Path, Request
from fastapi.responses import HTMLResponse

from pixelpal.api.forms import form_fields
from pixelpal.api.render import page, templates
from pixelpal.api.state import AppState, get_state
from pixelpal.memory.people import InputError, PersonRow, correct, list_people
from pixelpal.memory.people_views import FaceRef, person_face_samples, person_photo_counts
from pixelpal.memory.place_views import PlaceSummary, list_places
from pixelpal.memory.undo import UNDOABLE_OPS, undo_correction

router = APIRouter()


def _load(
    conn: sqlcipher3.Connection,
) -> tuple[list[PersonRow], list[PlaceSummary], dict[int, list[FaceRef]], dict[int, int]]:
    return (
        list_people(conn, include_hidden=False),
        list_places(conn),
        person_face_samples(conn),
        person_photo_counts(conn),
    )


def _as_id(text: str) -> int:
    if not (text.isascii() and text.isdecimal()) or int(text) < 1:
        raise InputError(f"'{text}' is not a valid id.")
    return int(text)


def _fragment(
    request: Request, text: str, kind: str, status: int, undo_id: int | None = None
) -> HTMLResponse:
    """A result line for HTMX. `kind` is `ok` or `error` (CSS classes in app.css).

    `undo_id` is a correction id; the line then shows an Undo button for it.
    """
    context = {"text": text, "kind": kind, "undo_id": undo_id}
    return templates.TemplateResponse(request, "people_result.html", context, status_code=status)


async def _apply(request: Request, op: str, args: Mapping[str, Any], done: str) -> HTMLResponse:
    state: AppState = get_state(request)
    try:
        correction_id = await asyncio.to_thread(
            correct, state.writer, op, relations=state.settings.state_relations, **args
        )
    except InputError as error:
        return _fragment(request, str(error), "error", 422)
    return _fragment(request, done, "ok", 200, correction_id if op in UNDOABLE_OPS else None)


def _merge_preview(conn: sqlcipher3.Connection, source: int, target: int) -> str:
    people = {p.id: p for p in list_people(conn, include_hidden=True)}
    lines = []
    for label, person_id in (("source", source), ("target", target)):
        person = people.get(person_id)
        if person is None:
            raise InputError(f"person {person_id} does not exist or was merged.")
        name = person.display_name or f"person {person_id}"
        lines.append(f"{label}: {name} ({person.faces} faces)")
    return "Merge would move the source into the target. " + "; ".join(lines) + ". Tick confirm."


@router.get("/people", response_class=HTMLResponse)
async def people_page(request: Request) -> HTMLResponse:
    state = get_state(request)
    persons, places, samples, photo_counts = await state.run(_load)
    # People without a name come first: naming them is the work that matters most.
    unnamed = [p for p in persons if not p.display_name]
    named = [p for p in persons if p.display_name]
    return page(
        request,
        "people.html",
        active="/people",
        named=named,
        unnamed=unnamed,
        places=places,
        samples=samples,
        photo_counts=photo_counts,
    )


@router.post("/people/{person_id}/rename", response_class=HTMLResponse)
async def rename_person(request: Request, person_id: int = Path(ge=1)) -> HTMLResponse:
    fields = await form_fields(request)
    args = {"person_id": person_id, "display_name": fields.get("display_name", "")}
    return await _apply(request, "rename", args, "Name saved.")


@router.post("/people/{person_id}/alias", response_class=HTMLResponse)
async def add_alias(request: Request, person_id: int = Path(ge=1)) -> HTMLResponse:
    fields = await form_fields(request)
    args = {"person_id": person_id, "alias": fields.get("alias", "")}
    return await _apply(request, "add_alias", args, "Alias added.")


@router.post("/people/{person_id}/self", response_class=HTMLResponse)
async def confirm_self(request: Request, person_id: int = Path(ge=1)) -> HTMLResponse:
    return await _apply(request, "confirm_self", {"person_id": person_id}, "Marked as you.")


@router.post("/people/merge", response_class=HTMLResponse)
async def merge_people(request: Request) -> HTMLResponse:
    fields = await form_fields(request)
    state = get_state(request)
    try:
        source = _as_id(fields.get("source", ""))
        target = _as_id(fields.get("target", ""))
        if fields.get("confirm") != "yes":
            preview = await state.run(lambda conn: _merge_preview(conn, source, target))
            raise InputError(preview)
    except InputError as error:
        return _fragment(request, str(error), "error", 422)
    args = {"source": source, "target": target}
    return await _apply(request, "merge_person", args, f"Merged {source} into {target}.")


@router.post("/places/{place_id}/rename", response_class=HTMLResponse)
async def rename_place(request: Request, place_id: int = Path(ge=1)) -> HTMLResponse:
    fields = await form_fields(request)
    args = {"place_id": place_id, "name": fields.get("name", "")}
    return await _apply(request, "rename_place", args, "Place name saved.")


@router.post("/corrections/{correction_id}/undo", response_class=HTMLResponse)
async def undo(request: Request, correction_id: int = Path(ge=1)) -> HTMLResponse:
    state = get_state(request)
    try:
        await asyncio.to_thread(undo_correction, state.writer, correction_id)
    except InputError as error:
        return _fragment(request, str(error), "error", 422)
    # Faces and places are re-derived by the next index run, not at once.
    return _fragment(request, "Undone. Faces and places update at the next index run.", "ok", 200)
