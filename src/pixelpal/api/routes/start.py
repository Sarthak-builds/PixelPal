"""The start page. Search arrives with the file index (phase 18)."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from pixelpal.api.render import page

router = APIRouter()


@router.get("/")
def start(request: Request) -> HTMLResponse:
    return page(request, "start.html", active="/")
