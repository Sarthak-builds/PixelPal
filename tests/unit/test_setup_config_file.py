from pathlib import Path

import pytest

from pixelpal.config import Settings
from pixelpal.setup.config_file import default_config_path, render, write_config


def test_settings_read_folders_from_file_when_no_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "config.toml"
    write_config(path, {"source_folders": ["D:/Photos/test"], "page_size": 30})
    monkeypatch.setenv("PP_CONFIG_PATH", str(path))
    settings = Settings()
    assert settings.source_folders == [Path("D:/Photos/test")]
    assert settings.page_size == 30


def test_environment_wins_over_file_when_both_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "config.toml"
    write_config(path, {"page_size": 30})
    monkeypatch.setenv("PP_CONFIG_PATH", str(path))
    monkeypatch.setenv("PP_PAGE_SIZE", "12")
    assert Settings().page_size == 12


def test_settings_use_defaults_when_file_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PP_CONFIG_PATH", str(tmp_path / "none.toml"))
    assert Settings().page_size == 24


def test_write_keeps_backslashes_and_quotes_when_path_has_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "config.toml"
    tricky = r'C:\Users\a "b"\Pictures'
    write_config(path, {"source_folders": [tricky]})
    monkeypatch.setenv("PP_CONFIG_PATH", str(path))
    assert Settings().source_folders == [Path(tricky)]


def test_write_is_atomic_when_replacing_a_file(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    write_config(path, {"page_size": 1})
    write_config(path, {"page_size": 2})
    assert "page_size = 2" in path.read_text(encoding="utf-8")
    assert not list(tmp_path.glob("*.tmp"))


def test_render_rejects_a_bad_key_when_it_holds_a_newline() -> None:
    with pytest.raises(ValueError):
        render({"a\nb": 1})


def test_setup_table_is_written_when_given() -> None:
    assert '[setup]\nstep = "folders"' in render({}, {"step": "folders"})


def test_default_path_uses_environment_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PP_CONFIG_PATH", "X:/c.toml")
    assert default_config_path() == Path("X:/c.toml")
