"""One place for templates. Every page gets the CSRF token so HTMX can send it."""

from pathlib import Path
from typing import Any

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from pixelpal.api.stages import BY_ID, PIPELINE

templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))
templates.env.globals["pipeline"] = PIPELINE
templates.env.globals["stage_info"] = BY_ID


def page(request: Request, template: str, active: str = "", **context: Any) -> HTMLResponse:
    """Render a template. `active` is the nav href to mark (for example "/people")."""
    state = request.app.state.pp
    until = state.reveals.get(request.state.sid)
    revealed = until if until is not None and state.clock() < until else None
    context.update(csrf=request.state.csrf, active=active, revealed_until=revealed)
    return templates.TemplateResponse(request, template, context)
