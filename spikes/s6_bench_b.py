"""S6 option B numbers: pywebview (Edge WebView2) window. Throwaway. Keep keyboard free."""
import ctypes
import statistics
import threading
import time
from ctypes import wintypes

import webview
from s6_launcher import (
    HOTKEY_CANDIDATES,
    MOD_NOREPEAT,
    WM_HOTKEY,
    can_register,
    press_hotkey,
    user32,
)

TITLE = "PixelPalS6"
hotkey = next(h for h in HOTKEY_CANDIDATES if can_register(h))
window = webview.create_window(
    TITLE, html="<input id=q autofocus style='font-size:20px'><div id=a>ok</div>",
    width=560, height=120, frameless=True, on_top=True, hidden=True,
)
started = time.perf_counter()


def hotkey_loop(stop: threading.Event) -> None:
    ok = user32.RegisterHotKey(None, 2, hotkey.modifiers | MOD_NOREPEAT, hotkey.vk)
    print(f"B hotkey={hotkey.name} registered={bool(ok)}", flush=True)
    msg = wintypes.MSG()
    while not stop.is_set():
        if user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1) and msg.message == WM_HOTKEY:
            window.show()
        time.sleep(0.002)
    user32.UnregisterHotKey(None, 2)


def driver() -> None:
    print(f"B cold_start_ms={(time.perf_counter() - started) * 1000:.0f}", flush=True)
    stop = threading.Event()
    threading.Thread(target=hotkey_loop, args=(stop,), daemon=True).start()
    time.sleep(1.0)
    hwnd = user32.FindWindowW(None, TITLE)
    latencies, focused = [], 0
    for _ in range(5):
        window.hide()
        time.sleep(0.6)
        start = time.perf_counter()
        press_hotkey(hotkey)
        while not user32.IsWindowVisible(hwnd) and time.perf_counter() - start < 3:
            time.sleep(0.001)
        latencies.append((time.perf_counter() - start) * 1000)
        time.sleep(0.3)
        focused += int(user32.GetForegroundWindow() == hwnd)
    print(f"B press_to_visible_ms median={statistics.median(latencies):.0f} "
          f"max={max(latencies):.0f} focus={focused}/5", flush=True)
    stop.set()
    window.destroy()


webview.start(driver, gui="edgechromium")
