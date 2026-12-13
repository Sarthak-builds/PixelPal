"""Launcher core. The window and the hotkey sit behind Protocols, so tests use fakes (CLAUDE.md)."""

from collections.abc import Callable
from typing import Protocol

from pixelpal.launcher.hotkey import Hotkey


class Window(Protocol):
    def load(self, url: str) -> None: ...
    def show(self) -> None: ...
    def hide(self) -> None: ...


class HotkeySource(Protocol):
    def start(self, hotkey: Hotkey, on_press: Callable[[], None]) -> bool:
        """Return False when another program owns the key combination."""
        ...

    def stop(self) -> None: ...


class HotkeyConflictError(RuntimeError):
    pass


class Launcher:
    """Loads the same page as the browser; the hotkey toggles the window."""

    def __init__(self, window: Window, source: HotkeySource, hotkey: Hotkey, url: str) -> None:
        self._window = window
        self._source = source
        self._hotkey = hotkey
        self._url = url
        self._visible = False

    def start(self) -> None:
        self._window.load(self._url)
        if not self._source.start(self._hotkey, self.toggle):
            raise HotkeyConflictError("another program owns this hotkey; change launcher_hotkey")

    def toggle(self) -> None:
        self._visible = not self._visible
        if self._visible:
            self._window.show()
        else:
            self._window.hide()

    def stop(self) -> None:
        self._source.stop()
