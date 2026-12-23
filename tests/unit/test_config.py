from pathlib import Path

import pytest

from pixelpal.config import Settings


def test_settings_load_defaults_when_env_empty(tmp_path: Path) -> None:
    settings = Settings()

    assert settings.db_path == tmp_path / "PixelPal" / "memory.db"


def test_settings_override_when_pp_env_set(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "other.db"))
    monkeypatch.setenv("PP_SERVE_PORT", "8123")

    settings = Settings()

    assert settings.db_path == tmp_path / "other.db"
    assert settings.serve_port == 8123


def test_default_db_path_uses_home_when_localappdata_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LOCALAPPDATA")

    settings = Settings()

    assert settings.db_path == Path.home() / ".local" / "share" / "PixelPal" / "memory.db"
