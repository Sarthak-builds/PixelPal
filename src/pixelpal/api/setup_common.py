"""Shared helpers for the wizard pages: steps, redirects, and rendering (spec 12)."""

from typing import Any

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse

from pixelpal.api.render import templates
from pixelpal.setup.context import SetupContext
from pixelpal.setup.state import ORDER, Step, next_step

TITLES = {
    Step.WELCOME: "Welcome",
    Step.FOLDERS: "Photo folders",
    Step.LOCATION: "Where to keep data",
    Step.PIN: "PIN",
    Step.RECOVERY: "Recovery code",
    Step.MODELS: "Models",
    Step.INDEXING: "Processing",
    Step.DONE: "Done",
    Step.FINISHED: "Finished",
}


def page_url(step: Step) -> str:
    return f"/setup/{step.value}"


def get_context(request: Request) -> SetupContext:
    ctx: SetupContext = request.app.state.setup
    return ctx


def guard_step(request: Request, step: Step) -> RedirectResponse | None:
    """A page for a later step than the stored one sends the person back to the stored step."""
    current = get_context(request).current_step()
    if ORDER.index(step) > ORDER.index(current):
        return RedirectResponse(page_url(current), status_code=303)
    return None


def advance(request: Request, step: Step) -> RedirectResponse:
    """Store the step after `step` (never moving backwards) and show it."""
    ctx = get_context(request)
    target = next_step(step)
    if ORDER.index(target) > ORDER.index(ctx.current_step()):
        ctx.store.set_step(target)
    return RedirectResponse(page_url(target), status_code=303)


def setup_page(request: Request, template: str, step: Step, **context: Any) -> HTMLResponse:
    """Render a wizard template. Wizard pages are never cached (they can hold the recovery code)."""
    steps = [
        {"slug": s.value, "title": TITLES[s], "state": _state(s, step)}
        for s in ORDER
        if s is not Step.FINISHED and (s is not Step.DONE or step is Step.DONE)
    ]
    context.update(csrf=request.state.csrf, step=step, steps=steps, title=TITLES[step])
    response = templates.TemplateResponse(request, template, context)
    response.headers["Cache-Control"] = "no-store"
    return response


def _state(candidate: Step, shown: Step) -> str:
    if candidate is shown:
        return "current"
    return "done" if ORDER.index(candidate) < ORDER.index(shown) else "todo"
