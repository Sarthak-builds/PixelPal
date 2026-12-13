import json
from pathlib import Path

import pytest

from pixelpal.config import Settings


def test_settings_load_defaults_when_env_empty(tmp_path: Path) -> None:
    settings = Settings()

    assert settings.db_path == tmp_path / "PixelPal" / "pixelpal.db"
    assert settings.home_tz == "Asia/Kolkata"


def test_settings_override_when_pp_env_set(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "other.db"))
    monkeypatch.setenv("PP_HOME_TZ", "UTC")

    settings = Settings()

    assert settings.db_path == tmp_path / "other.db"
    assert settings.home_tz == "UTC"


def test_default_db_path_uses_home_when_localappdata_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LOCALAPPDATA")

    settings = Settings()

    assert settings.db_path == Path.home() / ".local" / "share" / "PixelPal" / "pixelpal.db"


def test_source_folders_are_empty_when_env_empty() -> None:
    assert Settings().source_folders == []


def test_source_folders_load_from_json_list_when_pp_env_set(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("PP_SOURCE_FOLDERS", json.dumps([str(tmp_path / "a"), str(tmp_path / "b")]))

    assert Settings().source_folders == [tmp_path / "a", tmp_path / "b"]


def test_settings_reject_rrf_weights_when_count_is_not_three() -> None:
    with pytest.raises(ValueError, match="three"):
        Settings(search_rrf_weights=[1.0, 1.0])
