"""FastAPI app factory: Host check, session cookie, CSRF header (ADR 0015)."""

import hmac
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from pixelpal.api.routes import (
    corrections,
    data,
    documents,
    forget,
    graph,
    guide,
    jobs,
    people,
    photos,
    reveal,
    review,
    search,
    why,
)
from pixelpal.api.state import AppState

HERE = Path(__file__).resolve().parent
COOKIE = "pp_session"
CSRF_HEADER = "x-csrf-token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    ),
    "Referrer-Policy": "no-referrer",
}


def _with_headers(response: Response) -> Response:
    for name, value in SECURITY_HEADERS.items():
        response.headers[name] = value
    return response


def create_app(state: AppState) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.pp = state
    allowed_host = f"{state.settings.serve_host}:{state.settings.serve_port}"

    @app.middleware("http")
    async def guard(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # DNS rebinding: only the exact loopback Host is served.
        if request.headers.get("host") != allowed_host:
            return PlainTextResponse("bad host", status_code=400)
        if request.url.path == "/auth":
            return await call_next(request)
        sid = request.cookies.get(COOKIE, "")
        csrf = state.sessions.get(sid)
        if csrf is None:
            return PlainTextResponse("unauthorised", status_code=401)
        if request.method not in SAFE_METHODS:
            sent = request.headers.get(CSRF_HEADER, "")
            if not hmac.compare_digest(sent, csrf):
                return PlainTextResponse("bad csrf", status_code=403)
        request.state.sid = sid
        request.state.csrf = csrf
        return _with_headers(await call_next(request))

    @app.get("/auth")
    async def auth(token: str = "") -> Response:
        sid = state.open_session(token)
        if sid is None:
            return PlainTextResponse("unauthorised", status_code=401)
        response = RedirectResponse("/", status_code=303)
        response.set_cookie(COOKIE, sid, httponly=True, samesite="strict")
        return response

    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")
    for module in (
        photos,
        search,
        people,
        corrections,
        review,
        why,
        jobs,
        documents,
        reveal,
        forget,
    ):
        app.include_router(module.router)
    for module in (graph, guide, data):
        app.include_router(module.router)
    return app
