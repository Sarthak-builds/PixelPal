"""Search page and answer card (ticket 8.4). The pipeline runs in the writer job: it writes rows."""

import asyncio
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import sqlcipher3
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from pixelpal.api.forms import form_fields
from pixelpal.api.render import page
from pixelpal.api.routes.data import read_counts
from pixelpal.api.state import get_state
from pixelpal.memory.sensitive import is_sensitive
from pixelpal.perception.embedder import Embedder
from pixelpal.query.pipeline import PipelineDeps, ask
from pixelpal.query.types import Answer

router = APIRouter()
YEAR_MIN, YEAR_MAX = 1900, 2100


@router.get("/")
async def search_page(request: Request) -> HTMLResponse:
    counts = await get_state(request).run(read_counts)
    return page(request, "search.html", active="/", counts=counts)


def _year(raw: str) -> int | None:
    """None when empty. Raises ValueError when not a number or out of range."""
    text = raw.strip()
    if not text:
        return None
    year = int(text)
    if not YEAR_MIN <= year <= YEAR_MAX:
        raise ValueError(text)
    return year


def _embedder(request: Request) -> Embedder:
    """Built once per process, on first use (building it loads a model)."""
    app_state = request.app.state
    if not hasattr(app_state, "embedder"):
        app_state.embedder = get_state(request).embedder_factory()
    embedder: Embedder = app_state.embedder
    return embedder


def _sources(rows: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """One source line per result that has a score (the photo search rows)."""
    lines = [
        {"id": row["content_hash"][:12], "score": row["score"], "hits": row.get("hits", "")}
        for row in rows
        if "score" in row and "content_hash" in row
    ]
    return lines[:limit]


def _card_view(
    conn: sqlcipher3.Connection, deps: PipelineDeps, text: str, now: datetime, year: int | None
) -> dict[str, Any]:
    """Run the pipeline and the sensitive check in one job, so the card reads one snapshot."""
    outcome = ask(conn, deps, text, now=now, year=year)
    answer: Answer = outcome.answer
    limit = deps.settings.page_size
    shown = answer.photo_ids[:limit]
    return {
        "answer": answer,
        "photos": [(photo, is_sensitive(conn, photo)) for photo in shown],
        "sources": _sources(outcome.plan.rows, limit),
    }


@router.post("/card")  # POST: a card writes the query log, so it is not a safe GET
async def card(request: Request) -> HTMLResponse:
    state = get_state(request)
    fields = await form_fields(request)
    q, year = fields.get("q", ""), fields.get("year", "")
    try:
        year_value = _year(year)
    except ValueError:
        message = f"Year must be from {YEAR_MIN} to {YEAR_MAX}."
        return page(request, "_card.html", error=message)
    text = q.strip()
    if not text:
        return page(request, "_card.html", hint="Type a question about your photos.")
    deps = PipelineDeps(
        embedder=await asyncio.to_thread(_embedder, request),
        settings=state.settings,
        hmac_key=state.hmac_key,
        home_tz=ZoneInfo(state.settings.home_tz),
    )
    now = state.clock()
    view = await state.run(lambda conn: _card_view(conn, deps, text, now, year_value))
    return page(request, "_card.html", **view)
