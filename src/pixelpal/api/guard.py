"""Host check, session cookie, and CSRF header for every local web app (ADR 0015).

The main app and the setup wizard use the same guard, so there is one place for these rules.
"""

import hmac
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Protocol

from fastapi import FastAPI, Request, Response
from fastapi.responses import PlainTextResponse, RedirectResponse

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


class SessionRegistry(Protocol):
    """What the guard needs: the live sessions and the one-time launch token swap."""

    sessions: dict[str, str]  # session id -> csrf token

    def open_session(self, token: str) -> str | None: ...


@dataclass
class LaunchSessions:
    """One-time launch tokens and live sessions. Shared by the wizard and the main app."""

    pending_tokens: set[str] = field(default_factory=set)
    sessions: dict[str, str] = field(default_factory=dict)  # session id -> csrf token

    def new_launch_token(self) -> str:
        token = secrets.token_urlsafe(32)
        self.pending_tokens.add(token)
        return token

    def open_session(self, token: str) -> str | None:
        """Swap a one-time token for a session id. The token works once."""
        if token not in self.pending_tokens:
            return None
        self.pending_tokens.discard(token)
        sid = secrets.token_urlsafe(32)
        self.sessions[sid] = secrets.token_urlsafe(32)
        return sid


def _with_headers(response: Response) -> Response:
    for name, value in SECURITY_HEADERS.items():
        response.headers[name] = value
    return response


def install_guard(app: FastAPI, *, host: str, registry: SessionRegistry) -> None:
    @app.middleware("http")
    async def guard(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # DNS rebinding: only the exact loopback Host is served.
        if request.headers.get("host") != host:
            return PlainTextResponse("bad host", status_code=400)
        if request.url.path == "/auth":
            return await call_next(request)
        sid = request.cookies.get(COOKIE, "")
        csrf = registry.sessions.get(sid)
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
        sid = registry.open_session(token)
        if sid is None:
            return PlainTextResponse("unauthorised", status_code=401)
        response = RedirectResponse("/", status_code=303)
        response.set_cookie(COOKIE, sid, httponly=True, samesite="strict")
        return response
