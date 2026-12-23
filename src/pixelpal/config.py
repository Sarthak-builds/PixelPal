"""Settings: the one place for paths and defaults. Read from PP_* environment variables."""

import os
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_db_path() -> Path:
    # Read at call time, not import time, so tests can point it at a temp folder.
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "PixelPal" / "memory.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PP_", extra="ignore")

    db_path: Path = Field(default_factory=_default_db_path)

    # Web UI and launcher (ADR 0015, ADR 0021; spec 08). All start values.
    serve_host: Literal["127.0.0.1"] = "127.0.0.1"  # loopback only (CLAUDE.md section 10)
    serve_port: int = 8000
    # `Ctrl+Alt+Space` is taken on the owner's machine, so the default differs.
    launcher_hotkey: str = "ctrl+shift+space"
