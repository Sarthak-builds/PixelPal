import os
from pathlib import Path

import pytest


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
