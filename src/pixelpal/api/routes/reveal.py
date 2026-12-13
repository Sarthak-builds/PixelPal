"""PIN reveal (ADR 0015, ADR 0021): a session reveal token, held in memory only."""

from datetime import timedelta

import sqlcipher3
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from pixelpal.api.forms import form_fields
from pixelpal.api.pin import PIN_ERRORS, check_pin
from pixelpal.api.state import AppState, get_state
from pixelpal.memory.audit import write_audit

router = APIRouter()
ROUTE = "web:reveal"


def _message(text: str, css: str, status: int = 200) -> HTMLResponse:
    # Static texts only: nothing from the request is echoed back.
    return HTMLResponse(f'<p class="result-line {css}">{text}</p>', status_code=status)


async def _audit_reveal(state: AppState, target: str) -> None:
    def work(conn: sqlcipher3.Connection) -> None:
        write_audit(
            conn,
            "reveal",
            state.clock(),
            route=ROUTE,
            hmac_key=state.hmac_key,
            request=target,
            result_count=0,
            status="ok",
        )

    await state.run(work)


@router.post("/reveal")
async def reveal(request: Request) -> Response:
    state = get_state(request)
    fields = await form_fields(request)
    document = fields.get("document", "")
    target = (
        f"document:{int(document)}" if document.isascii() and document.isdecimal() else "session"
    )
    outcome = await check_pin(state, fields.get("pin", ""), ROUTE)
    if outcome != "ok":
        text, status = PIN_ERRORS[outcome]
        return _message(text, "error", status)
    await _audit_reveal(state, target)
    state.reveals[request.state.sid] = state.clock() + timedelta(
        minutes=state.settings.reveal_minutes
    )
    response = _message("Revealed. The page reloads.", "ok")
    response.headers["HX-Refresh"] = "true"
    return response


@router.post("/reveal/end")
async def end_reveal(request: Request) -> Response:
    get_state(request).reveals.pop(request.state.sid, None)
    response = _message("Hidden again.", "ok")
    response.headers["HX-Refresh"] = "true"
    return response
