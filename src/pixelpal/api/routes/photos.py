"""Serve photos by id only (ADR 0015). Never a path from a request."""

import re
from pathlib import Path

import sqlcipher3
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response

from pixelpal.api.state import get_state
from pixelpal.db.sql import load_sql

router = APIRouter()
_HASH = re.compile(r"[0-9a-f]{64}")


def _checked(content_hash: str) -> str:
    if not _HASH.fullmatch(content_hash):
        raise HTTPException(status_code=404)
    return content_hash


@router.get("/thumb/{content_hash}")
async def thumb(content_hash: str, request: Request) -> Response:
    state = get_state(request)
    content_hash = _checked(content_hash)

    def work(conn: sqlcipher3.Connection) -> bytes | None:
        row = conn.execute(load_sql("internal/select_thumbnail.sql"), (content_hash,)).fetchone()
        return None if row is None else bytes(row[0])

    data = await state.run(work)
    if data is None:
        raise HTTPException(status_code=404)
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/full/{content_hash}")
async def full(content_hash: str, request: Request) -> Response:
    state = get_state(request)
    content_hash = _checked(content_hash)

    def work(conn: sqlcipher3.Connection) -> str | None:
        row = conn.execute(load_sql("internal/select_present_file.sql"), (content_hash,))
        found = row.fetchone()
        return found[0] if found else None

    path = await state.run(work)
    if path is None or not Path(path).is_file():
        raise HTTPException(status_code=404)
    return FileResponse(path, headers={"Cache-Control": "no-store"})


@router.get("/face/{content_hash}/{face_index}")
async def face(content_hash: str, face_index: int, request: Request) -> Response:
    """A stored face crop by id."""
    state = get_state(request)
    content_hash = _checked(content_hash)
    if face_index < 0:
        raise HTTPException(status_code=404)

    def work(conn: sqlcipher3.Connection) -> bytes | None:
        row = conn.execute(
            load_sql("internal/select_face_crop.sql"), (content_hash, face_index)
        ).fetchone()
        return None if row is None else bytes(row[0])

    data = await state.run(work)
    if data is None:
        raise HTTPException(status_code=404)
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
