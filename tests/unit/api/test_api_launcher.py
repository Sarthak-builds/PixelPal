from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from pixelpal.api.launch import launch_url
from pixelpal.api.state import AppState
from pixelpal.config import Settings
from pixelpal.launcher.app import HotkeyConflictError, Launcher
from pixelpal.launcher.hotkey import MOD_CONTROL, MOD_SHIFT, Hotkey, HotkeyError, parse_hotkey


class FakeWindow:
    def __init__(self) -> None:
        self.url = ""
        self.events: list[str] = []

    def load(self, url: str) -> None:
        self.url = url

    def show(self) -> None:
        self.events.append("show")

    def hide(self) -> None:
        self.events.append("hide")


class FakeSource:
    def __init__(self, free: bool = True) -> None:
        self.free = free
        self.hotkey: Hotkey | None = None
        self.press: Callable[[], None] | None = None

    def start(self, hotkey: Hotkey, on_press: Callable[[], None]) -> bool:
        self.hotkey, self.press = hotkey, on_press
        return self.free

    def stop(self) -> None:
        self.press = None


def test_hotkey_read_from_config() -> None:
    parsed = parse_hotkey(Settings().launcher_hotkey)
    assert parsed == Hotkey(MOD_CONTROL | MOD_SHIFT, 0x20)


@pytest.mark.parametrize("bad", ["space", "ctrl+", "win+x", "ctrl+f13"])
def test_hotkey_error_when_text_is_invalid(bad: str) -> None:
    with pytest.raises(HotkeyError):
        parse_hotkey(bad)


def test_launcher_loads_same_html_as_browser(state: AppState, anon: TestClient) -> None:
    window, source = FakeWindow(), FakeSource()
    launcher = Launcher(window, source, parse_hotkey("ctrl+shift+space"), launch_url(state))
    launcher.start()
    token = window.url.split("token=")[1]
    page = anon.get(f"/auth?token={token}", follow_redirects=True)
    assert page.status_code == 200 and "PixelPal" in page.text


def test_window_toggles_when_hotkey_pressed() -> None:
    window, source = FakeWindow(), FakeSource()
    Launcher(window, source, parse_hotkey("alt+shift+p"), "http://x").start()
    assert source.press is not None
    source.press()
    source.press()
    assert window.events == ["show", "hide"]


def test_start_fails_when_hotkey_taken() -> None:
    launcher = Launcher(FakeWindow(), FakeSource(free=False), parse_hotkey("alt+shift+p"), "u")
    with pytest.raises(HotkeyConflictError):
        launcher.start()
