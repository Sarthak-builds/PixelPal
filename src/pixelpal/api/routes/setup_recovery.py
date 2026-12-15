"""Wizard page: recovery code (spec 12). Shown once; derived from the key on each GET.

It is never stored, never put in a URL, and never sent in a verify response. The person proves
they wrote it down by retyping three random groups (the challenge holds only group numbers).
"""

from html import escape

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from pixelpal.api.forms import form_fields
from pixelpal.api.setup_common import advance, get_context, guard_step, page_url, setup_page
from pixelpal.security.keys import recovery_code
from pixelpal.setup.context import SetupContext
from pixelpal.setup.recovery import Challenge, check_answers, make_challenge
from pixelpal.setup.state import ORDER, Step

router = APIRouter()
ANSWER_FIELDS = ("g1", "g2", "g3")
NO_KEY_MESSAGE = "No key found: go back to the data location step"
MISMATCH_MESSAGE = "These groups do not match. Check your paper copy."


def _passed(request: Request) -> RedirectResponse | None:
    """Once the step is after recovery, the code is never shown again."""
    current = get_context(request).current_step()
    if ORDER.index(current) > ORDER.index(Step.RECOVERY):
        return RedirectResponse(page_url(current), status_code=303)
    return None


def _challenge_for(ctx: SetupContext, session: str, code: str) -> Challenge:
    """One challenge per session, so a reload shows the same groups."""
    if session not in ctx.challenges:
        ctx.challenges[session] = make_challenge(code)
    return ctx.challenges[session]


def _fragment(message: str, status: int) -> HTMLResponse:
    body = f'<p class="result-line error">{escape(message)}</p>'
    return HTMLResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


@router.get("/setup/recovery")
async def recovery_page(request: Request) -> Response:
    redirect = guard_step(request, Step.RECOVERY) or _passed(request)
    if redirect is not None:
        return redirect
    ctx = get_context(request)
    key = ctx.key_store.get_key()
    if key is None:
        return _fragment(NO_KEY_MESSAGE, 409)
    code = recovery_code(key)
    challenge = _challenge_for(ctx, request.state.sid, code)
    return setup_page(
        request,
        "setup_recovery.html",
        Step.RECOVERY,
        code=code,
        positions=challenge.positions,
    )


@router.post("/setup/recovery/verify")
async def recovery_verify(request: Request) -> Response:
    redirect = guard_step(request, Step.RECOVERY) or _passed(request)
    if redirect is not None:
        return redirect
    ctx = get_context(request)
    key = ctx.key_store.get_key()
    if key is None:
        return _fragment(NO_KEY_MESSAGE, 409)
    code = recovery_code(key)
    session = request.state.sid
    challenge = _challenge_for(ctx, session, code)
    fields = await form_fields(request)
    answers = [fields.get(name, "") for name in ANSWER_FIELDS]
    if not check_answers(code, challenge, answers):
        return _fragment(MISMATCH_MESSAGE, 422)
    ctx.challenges.pop(session, None)
    moved = advance(request, Step.RECOVERY)
    # htmx would swap a followed 303 into the form; HX-Redirect moves the whole page instead.
    return Response(
        status_code=204,
        headers={"HX-Redirect": moved.headers["location"], "Cache-Control": "no-store"},
    )
