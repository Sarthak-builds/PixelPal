"""Review page: one open item at a time (ADR 0011, ticket 8.6).

Answers go through memory.review.answer_item, the same code as `pp review`. Skip writes nothing.
"""

import asyncio
import json
from typing import Any

import sqlcipher3
from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import HTMLResponse

from pixelpal.api.forms import form_fields
from pixelpal.api.render import page, templates
from pixelpal.api.state import get_state
from pixelpal.db.sql import load_sql
from pixelpal.memory.people_views import FaceGroup, review_face_groups
from pixelpal.memory.review import ANSWER_STALE, ReviewItem, answer_item, card, open_items

router = APIRouter()
CHOICES = frozenset({"yes", "no", "skip"})


def _count(conn: sqlcipher3.Connection) -> int:
    return int(conn.execute(load_sql("internal/count_open_review_items.sql")).fetchone()[0])


def _row_item(row: Any) -> ReviewItem | None:
    return None if row is None else ReviewItem(row[0], row[1], json.loads(row[2]))


def _next_item(conn: sqlcipher3.Connection, after: int | None) -> ReviewItem | None:
    """The first open item after `after`, else the oldest open item (wraps round)."""
    if after is not None:
        row = conn.execute(load_sql("internal/select_next_open_review_item.sql"), (after,))
        found = _row_item(row.fetchone())
        if found is not None:
            return found
    items = open_items(conn, limit=1)
    return items[0] if items else None


def _open_item(conn: sqlcipher3.Connection, item_id: int) -> ReviewItem | None:
    row = conn.execute(load_sql("internal/select_open_review_item.sql"), (item_id,))
    return _row_item(row.fetchone())


def _view(
    item: ReviewItem | None,
    count: int,
    result: str | None = None,
    groups: list[FaceGroup] | None = None,
) -> dict[str, Any]:
    text = card(item) if item is not None else ""
    return {
        "item": item,
        "text": text,
        "count": count,
        "result": result,
        "face_groups": groups or [],
    }


def _item_and_faces(
    conn: sqlcipher3.Connection, after: int | None
) -> tuple[ReviewItem | None, int, list[FaceGroup]]:
    item = _next_item(conn, after)
    groups = review_face_groups(conn, item) if item is not None else []
    return item, _count(conn), groups


def _result_text(answer: str) -> str:
    if answer == ANSWER_STALE:
        return "Not applied. The persons changed since this item was made."
    return f"Saved: {answer}."


def _error(message: str, status: int) -> HTMLResponse:
    return HTMLResponse(f'<p class="error">{message}</p>', status_code=status)


@router.get("/review", response_class=HTMLResponse)
async def review_page(request: Request, after: int | None = Query(None)) -> HTMLResponse:
    state = get_state(request)
    item, count, groups = await state.run(lambda conn: _item_and_faces(conn, after))
    return page(request, "review.html", active="/review", **_view(item, count, None, groups))


@router.post("/review/{item_id}/answer", response_model=None)
async def review_answer(request: Request, item_id: int) -> Response:
    state = get_state(request)
    choice = (await form_fields(request)).get("choice", "")
    if choice not in CHOICES:
        return _error("Unknown choice.", 400)
    item = await state.run(lambda conn: _open_item(conn, item_id))
    if item is None:
        return _error("This item is not open any more.", 404)
    after, result = None, "Skipped. The item is still open."
    if choice == "skip":
        after = item_id
    else:
        answer = await asyncio.to_thread(answer_item, state.writer, item, yes=choice == "yes")
        result = _result_text(answer)
    nxt, count, groups = await state.run(lambda conn: _item_and_faces(conn, after))
    return templates.TemplateResponse(
        request, "review_item.html", _view(nxt, count, result, groups)
    )
