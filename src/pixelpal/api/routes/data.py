"""Data page and help pages. Counts come from one SQL file; the help pages are static text."""

import sqlcipher3
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from pixelpal.api.render import page
from pixelpal.api.state import get_state
from pixelpal.db.sql import load_sql

router = APIRouter()
COUNT_LABELS = (
    ("photos", "Photos"),
    ("people", "People"),
    ("places", "Places"),
    ("episodes", "Trips and events"),
    ("documents", "Documents"),
    ("facts", "Facts"),
)


def read_counts(conn: sqlcipher3.Connection) -> list[tuple[str, int]]:
    row = conn.execute(load_sql("internal/select_memory_counts.sql")).fetchone()
    return [(label, int(row[i])) for i, (_, label) in enumerate(COUNT_LABELS)]


@router.get("/data", response_class=HTMLResponse)
async def data_page(request: Request) -> HTMLResponse:
    counts = await get_state(request).run(read_counts)
    return page(request, "data.html", active="/data", counts=counts)


@router.get("/faq", response_class=HTMLResponse)
def faq(request: Request) -> HTMLResponse:
    return page(request, "faq.html", active="/faq")


@router.get("/privacy", response_class=HTMLResponse)
def privacy(request: Request) -> HTMLResponse:
    return page(request, "privacy.html", active="/privacy")


@router.get("/about", response_class=HTMLResponse)
def about(request: Request) -> HTMLResponse:
    return page(request, "about.html", active="/about")
