"""Real window (pywebview) and real hotkey (ctypes RegisterHotKey). Windows only; needs a desktop.

Covered by the `integration` marker, not by unit tests (spike S6 measured both).
"""

import ctypes
import threading
from collections.abc import Callable
from ctypes import wintypes
from typing import Any

from pixelpal.launcher.hotkey import Hotkey

MOD_NOREPEAT, WM_HOTKEY, WM_QUIT = 0x4000, 0x0312, 0x0012


class Win32HotkeySource:
    def __init__(self) -> None:
        self._thread_id = 0
        self._thread: threading.Thread | None = None

    def start(self, hotkey: Hotkey, on_press: Callable[[], None]) -> bool:
        ready = threading.Event()
        result: list[bool] = []

        def loop() -> None:
            user32 = ctypes.windll.user32
            self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
            ok = bool(user32.RegisterHotKey(None, 1, hotkey.modifiers | MOD_NOREPEAT, hotkey.vk))
            result.append(ok)
            ready.set()
            msg = wintypes.MSG()
            while ok and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    on_press()
            if ok:
                user32.UnregisterHotKey(None, 1)

        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()
        ready.wait(5)
        return bool(result and result[0])

    def stop(self) -> None:
        if self._thread_id:
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)


class WebviewWindow:
    """A frameless, always-on-top pywebview window, hidden until the hotkey."""

    def __init__(self, width: int = 640, height: int = 480) -> None:
        import webview  # optional extra `launcher`

        self._webview = webview
        self._width, self._height = width, height
        self._window: Any = None

    def load(self, url: str) -> None:
        self._window = self._webview.create_window(
            "PixelPal",
            url,
            width=self._width,
            height=self._height,
            frameless=True,
            on_top=True,
            hidden=True,
        )

    def show(self) -> None:
        self._window.show()

    def hide(self) -> None:
        self._window.hide()

    def run(self) -> None:
        self._webview.start()
