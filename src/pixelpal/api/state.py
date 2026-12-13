"""Per-process state of the web UI. Nothing here is written to disk (ADR 0015)."""

import asyncio
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import TypeVar

import sqlcipher3
from fastapi import Request

from pixelpal.config import Settings
from pixelpal.db.writer import Writer
from pixelpal.perception.embedder import Embedder

T = TypeVar("T")


@dataclass
class AppState:
    settings: Settings
    writer: Writer
    hmac_key: bytes
    embedder_factory: Callable[[], Embedder]
    clock: Callable[[], datetime]
    pending_tokens: set[str] = field(default_factory=set)
    sessions: dict[str, str] = field(default_factory=dict)  # session id -> csrf token
    reveals: dict[str, datetime] = field(default_factory=dict)  # session id -> expiry (UTC)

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

    def is_revealed(self, sid: str) -> bool:
        until = self.reveals.get(sid)
        return until is not None and self.clock() < until

    async def run(self, fn: Callable[[sqlcipher3.Connection], T]) -> T:
        """Run a job on the one writer thread and wait for it without blocking the loop."""
        return await asyncio.wrap_future(self.writer.submit(fn))


def get_state(request: Request) -> AppState:
    state: AppState = request.app.state.pp
    return state
