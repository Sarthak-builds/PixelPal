"""One person's page: faces, name, photos, merge (spec 14). Read-only except through forms."""

import sqlcipher3
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse

from pixelpal.api.render import page
from pixelpal.api.state import get_state
from pixelpal.memory.people import PersonRow, list_people
from pixelpal.memory.people_views import (
    FaceRef,
    person_face_samples,
    person_photo_counts,
    person_photos,
)

router = APIRouter()
FACES_SHOWN = 12


def _load(
    conn: sqlcipher3.Connection, person_id: int, limit: int, offset: int
) -> tuple[PersonRow | None, list[PersonRow], list[FaceRef], int, list[str]]:
    people = list_people(conn, include_hidden=False)
    person = next((p for p in people if p.id == person_id), None)
    if person is None:
        return None, people, [], 0, []
    faces = person_face_samples(conn, FACES_SHOWN).get(person_id, [])
    total = person_photo_counts(conn).get(person_id, 0)
    return person, people, faces, total, person_photos(conn, person_id, limit=limit, offset=offset)


@router.get("/people/{person_id}", response_class=HTMLResponse)
async def person_page(
    request: Request, person_id: int, offset: int = Query(0, ge=0)
) -> HTMLResponse:
    state = get_state(request)
    limit = state.settings.page_size * 2
    person, people, faces, total, photos = await state.run(
        lambda conn: _load(conn, person_id, limit, offset)
    )
    if person is None:
        raise HTTPException(status_code=404)
    return page(
        request,
        "person.html",
        active="/people",
        person=person,
        others=[p for p in people if p.id != person_id],
        faces=faces,
        photo_total=total,
        photos=photos,
        next_offset=offset + limit if offset + limit < total else None,
        prev_offset=max(offset - limit, 0) if offset > 0 else None,
    )
