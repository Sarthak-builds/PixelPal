"""The library as a plain thumbnail grid, newest first (spec 14)."""

import sqlcipher3
from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse

from pixelpal.api.render import page
from pixelpal.api.state import get_state
from pixelpal.db.sql import load_sql
from pixelpal.memory.people_views import photo_page

router = APIRouter()


def _load(conn: sqlcipher3.Connection, limit: int, offset: int) -> tuple[int, list[str]]:
    total = int(conn.execute(load_sql("internal/select_photo_total.sql")).fetchone()[0])
    return total, photo_page(conn, limit=limit, offset=offset)


@router.get("/photos", response_class=HTMLResponse)
async def photos(request: Request, offset: int = Query(0, ge=0)) -> HTMLResponse:
    state = get_state(request)
    limit = state.settings.page_size * 2
    total, hashes = await state.run(lambda conn: _load(conn, limit, offset))
    return page(
        request,
        "photos.html",
        active="/photos",
        total=total,
        photos=hashes,
        first=offset + 1 if hashes else 0,
        last=offset + len(hashes),
        next_offset=offset + limit if offset + limit < total else None,
        prev_offset=max(offset - limit, 0) if offset > 0 else None,
    )
