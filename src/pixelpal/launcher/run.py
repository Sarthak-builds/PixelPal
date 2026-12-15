"""Wire the launcher: server in a thread, hidden window, global hotkey. Needs a desktop."""

import threading
import time

import uvicorn

from pixelpal.api.gateway import Gateway
from pixelpal.api.launch import check_port_free
from pixelpal.launcher.app import Launcher
from pixelpal.launcher.hotkey import parse_hotkey
from pixelpal.launcher.windows import WebviewWindow, Win32HotkeySource

STARTUP_WAIT_SECONDS = 10.0


def run_launcher(gateway: Gateway) -> None:  # pragma: no cover (needs a desktop; integration)
    """Same gateway as `pp serve`: the window shows the wizard first on a fresh machine."""
    s = gateway.ctx.settings()
    check_port_free(s.serve_host, s.serve_port)
    config = uvicorn.Config(gateway, host=s.serve_host, port=s.serve_port, log_config=None)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + STARTUP_WAIT_SECONDS
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    window = WebviewWindow()
    url = (
        f"http://{s.serve_host}:{s.serve_port}/auth?token={gateway.ctx.registry.new_launch_token()}"
    )
    launcher = Launcher(window, Win32HotkeySource(), parse_hotkey(s.launcher_hotkey), url)
    launcher.start()
    try:
        window.run()
    finally:
        launcher.stop()
        server.should_exit = True
        thread.join(timeout=5)
        gateway.close()
