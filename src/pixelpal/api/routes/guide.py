"""Guide page: the full process in order, with what each step does and why. Static text only."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from pixelpal.api.render import page

router = APIRouter()


@router.get("/guide", response_class=HTMLResponse)
def guide(request: Request) -> HTMLResponse:
    return page(request, "guide.html", active="/guide")
