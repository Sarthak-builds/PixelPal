"""Wire the launcher: server in a thread, hidden window, global hotkey. Needs a desktop."""

import threading
import time

import uvicorn

from pixelpal.api.app import create_app
from pixelpal.api.launch import check_port_free, launch_url
from pixelpal.api.state import AppState
from pixelpal.launcher.app import Launcher
from pixelpal.launcher.hotkey import parse_hotkey
from pixelpal.launcher.windows import WebviewWindow, Win32HotkeySource

STARTUP_WAIT_SECONDS = 10.0


def run_launcher(state: AppState) -> None:  # pragma: no cover (needs a desktop; integration)
    """The window shows the same app as `pp serve`."""
    s = state.settings
    check_port_free(s.serve_host, s.serve_port)
    config = uvicorn.Config(
        create_app(state), host=s.serve_host, port=s.serve_port, log_config=None
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + STARTUP_WAIT_SECONDS
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    window = WebviewWindow()
    launcher = Launcher(
        window, Win32HotkeySource(), parse_hotkey(s.launcher_hotkey), launch_url(state)
    )
    launcher.start()
    try:
        window.run()
    finally:
        launcher.stop()
        server.should_exit = True
        thread.join(timeout=5)
