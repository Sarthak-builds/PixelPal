"""Start the server: port check, one-time token, browser (ADR 0015)."""

import socket
import threading
import time
import webbrowser
from collections.abc import Callable
from typing import Any

import uvicorn

from pixelpal.api.app import create_app
from pixelpal.api.gateway import Gateway
from pixelpal.api.state import AppState

READY_WAIT_SECONDS = 10.0
ASGIApp = Any  # any ASGI callable: the main app or the gateway


class PortBusyError(RuntimeError):
    pass


def check_port_free(host: str, port: int) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if probe.connect_ex((host, port)) == 0:
            raise PortBusyError(f"port {port} on {host} is busy")


def launch_url(state: AppState) -> str:
    s = state.settings
    return f"http://{s.serve_host}:{s.serve_port}/auth?token={state.new_launch_token()}"


def serve_app(
    app: ASGIApp,
    *,
    host: str,
    port: int,
    url: str,
    opener: Callable[[str], object] = webbrowser.open,
) -> None:
    """Run any ASGI app, and open `url` in the browser once the server listens."""
    check_port_free(host, port)
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_config=None))

    def open_when_ready() -> None:
        deadline = time.monotonic() + READY_WAIT_SECONDS
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.05)
        if server.started:
            opener(url)

    threading.Thread(target=open_when_ready, daemon=True).start()
    server.run()


def serve(state: AppState, opener: Callable[[str], object] = webbrowser.open) -> None:
    s = state.settings
    serve_app(
        create_app(state),
        host=s.serve_host,
        port=s.serve_port,
        url=launch_url(state),
        opener=opener,
    )


def serve_gateway(gateway: Gateway, opener: Callable[[str], object] = webbrowser.open) -> None:
    """The first-run entry: the wizard until setup is complete, then the normal app."""
    s = gateway.ctx.settings()
    token = gateway.ctx.registry.new_launch_token()
    url = f"http://{s.serve_host}:{s.serve_port}/auth?token={token}"
    try:
        serve_app(gateway, host=s.serve_host, port=s.serve_port, url=url, opener=opener)
    finally:
        gateway.close()
