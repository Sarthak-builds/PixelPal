"""Result lines for HTMX forms, shared by the people and corrections routes (ticket 8.5)."""

import asyncio
from collections.abc import Mapping
from typing import Any

from fastapi import Request
from fastapi.responses import HTMLResponse

from pixelpal.api.render import templates
from pixelpal.api.state import AppState, get_state
from pixelpal.memory.people import InputError, correct
from pixelpal.memory.undo import UNDOABLE_OPS


def result_line(
    request: Request, text: str, kind: str, status: int, undo_id: int | None = None
) -> HTMLResponse:
    """A result line. `kind` is `ok` or `error` (CSS classes in app.css)."""
    context = {"text": text, "kind": kind, "undo_id": undo_id}
    return templates.TemplateResponse(request, "people_result.html", context, status_code=status)


async def run_correction(
    request: Request, op: str, args: Mapping[str, Any], done: str
) -> HTMLResponse:
    """Run one checked correction. A reversible op gets an Undo button on its result line."""
    state: AppState = get_state(request)
    try:
        correction_id = await asyncio.to_thread(
            correct, state.writer, op, relations=state.settings.state_relations, **args
        )
    except InputError as error:
        return result_line(request, str(error), "error", 422)
    return result_line(request, done, "ok", 200, correction_id if op in UNDOABLE_OPS else None)
