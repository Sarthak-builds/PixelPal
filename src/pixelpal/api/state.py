"""Per-process state of the web UI. Nothing here is written to disk (ADR 0015)."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import TypeVar

import sqlcipher3
from fastapi import Request

from pixelpal.api.guard import LaunchSessions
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
    registry: LaunchSessions = field(default_factory=LaunchSessions)
    reveals: dict[str, datetime] = field(default_factory=dict)  # session id -> expiry (UTC)

    @property
    def sessions(self) -> dict[str, str]:
        return self.registry.sessions

    @property
    def pending_tokens(self) -> set[str]:
        return self.registry.pending_tokens

    def new_launch_token(self) -> str:
        return self.registry.new_launch_token()

    def open_session(self, token: str) -> str | None:
        return self.registry.open_session(token)

    def is_revealed(self, sid: str) -> bool:
        until = self.reveals.get(sid)
        return until is not None and self.clock() < until

    async def run(self, fn: Callable[[sqlcipher3.Connection], T]) -> T:
        """Run a job on the one writer thread and wait for it without blocking the loop."""
        return await asyncio.wrap_future(self.writer.submit(fn))


def get_state(request: Request) -> AppState:
    state: AppState = request.app.state.pp
    return state
