"""Settings: the one place for paths and defaults. Read from PP_* environment variables."""

import os
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_db_path() -> Path:
    # Read at call time, not import time, so tests can point it at a temp folder.
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "PixelPal" / "pixelpal.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PP_", extra="ignore")

    db_path: Path = Field(default_factory=_default_db_path)
    home_tz: str = "Asia/Kolkata"
    # PP_SOURCE_FOLDERS is a JSON list of folder paths.
    source_folders: list[Path] = Field(default_factory=list)
