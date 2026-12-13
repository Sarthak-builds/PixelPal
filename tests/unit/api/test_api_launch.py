import socket

import pytest

from pixelpal.api.launch import PortBusyError, check_port_free, launch_url
from pixelpal.api.state import AppState


def test_start_fails_when_port_busy() -> None:
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        with pytest.raises(PortBusyError):
            check_port_free("127.0.0.1", busy.getsockname()[1])


def test_launch_url_holds_a_one_time_token(state: AppState) -> None:
    url = launch_url(state)
    token = url.split("token=")[1]
    assert state.open_session(token) is not None
    assert state.open_session(token) is None
