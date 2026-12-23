import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pixelpal.api.app import create_app
from pixelpal.api.state import AppState
from pixelpal.config import Settings
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.security.keys import KeyStore


class FakeKeyStore:
    """A key store that keeps the key in memory. A fake, not a mock: it really stores."""

    def __init__(self) -> None:
        self.key: str | None = None

    def get_key(self) -> str | None:
        return self.key

    def set_key(self, key_hex: str) -> None:
        self.key = key_hex


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep the developer's real PP_* variables and LOCALAPPDATA out of every test."""
    for name in [n for n in os.environ if n.startswith("PP_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))


@pytest.fixture
def key_store() -> FakeKeyStore:
    return FakeKeyStore()


# --- Web UI fixtures (tests/unit/api) ---
BASE = "http://127.0.0.1:8000"
NOW = datetime(2026, 12, 14, 12, 0, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kw: float) -> None:
        self.now += timedelta(**kw)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def state(tmp_path: Path, key_store: KeyStore, clock: Clock) -> Iterator[AppState]:
    db = tmp_path / "pp.db"
    init_database(db, SQL_DIR / "schema", key_store)
    settings = Settings(db_path=db)
    key = key_store.get_key()
    assert key is not None
    with Writer(db, key) as writer:
        yield AppState(
            settings=settings,
            writer=writer,
            clock=clock,
        )


@pytest.fixture
def anon(state: AppState) -> TestClient:
    """A client with no session."""
    return TestClient(create_app(state), base_url=BASE)


@pytest.fixture
def client(state: AppState) -> TestClient:
    """A client with a valid session cookie and the CSRF header preset."""
    c = TestClient(create_app(state), base_url=BASE)
    r = c.get(f"/auth?token={state.new_launch_token()}", follow_redirects=False)
    assert r.status_code == 303
    sid = c.cookies["pp_session"]
    c.headers["x-csrf-token"] = state.sessions[sid]
    return c
