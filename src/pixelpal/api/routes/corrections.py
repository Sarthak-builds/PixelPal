"""Undo and the pickers for split, assign, not-this-person and set-place (spec 08, ticket 8.5).

Each route checks the input through `memory.people`, then appends one correction row. The pages
show photo thumbnails (served by id, blurred when sensitive); no face crop route exists.
"""

import asyncio

from fastapi import APIRouter, Path, Request
from fastapi.responses import HTMLResponse

from pixelpal.api.forms import form_fields, form_lists
from pixelpal.api.render import page
from pixelpal.api.results import result_line, run_correction
from pixelpal.api.state import get_state
from pixelpal.memory.people import InputError, parse_id, person_view, require_faces_of_person
from pixelpal.memory.undo import undo_correction

router = APIRouter()
HASH = r"^[0-9a-f]{6,64}$"


@router.get("/people/{person_id}", response_class=HTMLResponse)
async def person_page(request: Request, person_id: int = Path(ge=1)) -> HTMLResponse:
    state = get_state(request)
    try:
        person, others, faces = await state.run(lambda conn: person_view(conn, person_id))
    except InputError:
        return HTMLResponse("person not found", status_code=404)
    return page(request, "person.html", active="/people", person=person, others=others, faces=faces)


@router.post("/corrections/{correction_id}/undo", response_class=HTMLResponse)
async def undo(request: Request, correction_id: int = Path(ge=1)) -> HTMLResponse:
    state = get_state(request)
    try:
        await asyncio.to_thread(undo_correction, state.writer, correction_id)
    except InputError as error:
        return result_line(request, str(error), "error", 422)
    # Faces and places are re-derived by the next index run, not at once.
    return result_line(request, "Undone. Faces and places update at the next index run.", "ok", 200)


@router.post("/people/{person_id}/split", response_class=HTMLResponse)
async def split_person(request: Request, person_id: int = Path(ge=1)) -> HTMLResponse:
    state = get_state(request)
    posted = (await form_lists(request)).get("faces", [])
    try:
        faces = await state.run(lambda conn: require_faces_of_person(conn, person_id, posted))
    except InputError as error:
        return result_line(request, str(error), "error", 422)
    return await run_correction(
        request, "split_person", {"faces": faces}, f"Moved {len(faces)} faces."
    )


async def _face_action(
    request: Request, op: str, content_hash: str, face_index: int, done: str
) -> HTMLResponse:
    """The assign and not-this-person routes differ only in the op and the message."""
    fields = await form_fields(request)
    try:
        person = parse_id(fields.get("person_id", ""))
    except InputError as error:
        return result_line(request, str(error), "error", 422)
    args = {"face": f"{content_hash}:{face_index}", "person_id": person}
    return await run_correction(request, op, args, done)


@router.post("/faces/{content_hash}/{face_index}/assign", response_class=HTMLResponse)
async def assign_face(
    request: Request, content_hash: str = Path(pattern=HASH), face_index: int = Path(ge=0)
) -> HTMLResponse:
    return await _face_action(request, "assign_face", content_hash, face_index, "Face assigned.")


@router.post("/faces/{content_hash}/{face_index}/not", response_class=HTMLResponse)
async def not_this_person(
    request: Request, content_hash: str = Path(pattern=HASH), face_index: int = Path(ge=0)
) -> HTMLResponse:
    done = "Face removed from this person."
    return await _face_action(request, "not_this_person", content_hash, face_index, done)


@router.post("/photos/{content_hash}/place", response_class=HTMLResponse)
async def set_place(request: Request, content_hash: str = Path(pattern=HASH)) -> HTMLResponse:
    fields = await form_fields(request)
    args = {"content_hash": content_hash, "name": fields.get("name", "")}
    return await run_correction(request, "set_place", args, "Place saved.")
