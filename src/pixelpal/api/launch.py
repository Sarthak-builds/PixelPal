"""Start the server: port check, one-time token, browser (ADR 0015)."""

import socket
import threading
import time
import webbrowser
from collections.abc import Callable

import uvicorn

from pixelpal.api.app import create_app
from pixelpal.api.state import AppState

READY_WAIT_SECONDS = 10.0


class PortBusyError(RuntimeError):
    pass


def check_port_free(host: str, port: int) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if probe.connect_ex((host, port)) == 0:
            raise PortBusyError(f"port {port} on {host} is busy")


def launch_url(state: AppState) -> str:
    s = state.settings
    return f"http://{s.serve_host}:{s.serve_port}/auth?token={state.new_launch_token()}"


def serve(state: AppState, opener: Callable[[str], object] = webbrowser.open) -> None:
    s = state.settings
    check_port_free(s.serve_host, s.serve_port)
    config = uvicorn.Config(
        create_app(state), host=s.serve_host, port=s.serve_port, log_config=None
    )
    server = uvicorn.Server(config)
    url = launch_url(state)

    def open_when_ready() -> None:
        deadline = time.monotonic() + READY_WAIT_SECONDS
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.05)
        if server.started:
            opener(url)

    threading.Thread(target=open_when_ready, daemon=True).start()
    server.run()
