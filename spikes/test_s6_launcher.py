"""S6 tests: need a Windows desktop. They press real keys, so keep the keyboard free."""
import time

import pytest
from s6_launcher import HOTKEY_CANDIDATES, TkLauncher, can_register, press_hotkey

pytestmark = pytest.mark.integration


def wait_until(condition, timeout_s: float = 3.0) -> bool:
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def launcher():
    # Some combinations are owned by other programs (S6 records which), so use a free one.
    hotkey = next(h for h in HOTKEY_CANDIDATES if can_register(h))
    app = TkLauncher(hotkey, fetch_answer=lambda q: f"Answer for: {q}")
    app.start()
    yield app
    app.stop()


def test_hotkey_opens_window_when_pressed(launcher: TkLauncher) -> None:
    assert launcher.registered, "hotkey did not register (conflict with another program?)"

    press_hotkey(launcher.hotkey)

    assert wait_until(lambda: launcher.is_visible)


def test_window_shows_answer_when_api_returns_result(launcher: TkLauncher) -> None:
    launcher.submit("how many gym visits in November")

    assert wait_until(lambda: launcher.answer_text == "Answer for: how many gym visits in November")
