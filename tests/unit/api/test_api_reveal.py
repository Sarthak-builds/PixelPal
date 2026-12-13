from pathlib import Path

from fastapi.testclient import TestClient
from seed import add_photo, h

from pixelpal.api.state import AppState


def _audit(state: AppState) -> list[tuple[str, str, int, str]]:
    sql = "select event, route, result_count, status from audit_log order by id"
    return [tuple(r) for r in state.writer.submit(lambda c: c.execute(sql).fetchall()).result()]


def test_reveal_token_set_when_pin_correct(
    client: TestClient, state: AppState, pin_set: str
) -> None:
    r = client.post("/reveal", content=f"pin={pin_set}")
    assert r.status_code == 200 and r.headers["hx-refresh"] == "true"
    assert state.is_revealed(client.cookies["pp_session"])


def test_reveal_refused_when_pin_wrong(client: TestClient, state: AppState, pin_set: str) -> None:
    assert client.post("/reveal", content="pin=000000").status_code == 403
    assert not state.is_revealed(client.cookies["pp_session"])


def test_reveal_conflict_when_no_pin_set(client: TestClient) -> None:
    assert client.post("/reveal", content="pin=123456").status_code == 409


def test_lock_after_five_wrong_pins(client: TestClient, pin_set: str) -> None:
    for _ in range(5):
        client.post("/reveal", content="pin=000000")
    assert client.post("/reveal", content=f"pin={pin_set}").status_code == 423


def test_reveal_token_expires_after_five_minutes(
    client: TestClient,
    state: AppState,
    pin_set: str,
    clock,
    tmp_path: Path,  # noqa: ANN001
) -> None:
    add_photo(state, h(3), tmp_path, sensitive=True)
    client.post("/reveal", content=f"pin={pin_set}")
    assert client.get(f"/full/{h(3)}").status_code == 200
    clock.advance(minutes=5, seconds=1)
    assert client.get(f"/full/{h(3)}").status_code == 403


def test_audit_row_written_when_reveal_or_failed_pin(
    client: TestClient, state: AppState, pin_set: str
) -> None:
    client.post("/reveal", content="pin=000000")
    client.post("/reveal", content=f"pin={pin_set}")
    events = [e[0] for e in _audit(state)]
    assert "pin_failed" in events and "reveal" in events


def test_audit_row_has_no_query_text_or_pin(
    client: TestClient, state: AppState, pin_set: str
) -> None:
    client.post("/reveal", content=f"pin={pin_set}&document=7")
    dump = repr(_audit(state)) + repr(
        state.writer.submit(
            lambda c: c.execute("select request_hmac from audit_log").fetchall()
        ).result()
    )
    assert pin_set not in dump and "document:7" not in dump


def test_hidden_again_when_reveal_ended(client: TestClient, state: AppState, pin_set: str) -> None:
    client.post("/reveal", content=f"pin={pin_set}")
    client.post("/reveal/end")
    assert not state.is_revealed(client.cookies["pp_session"])


def test_reveal_post_needs_csrf(client: TestClient) -> None:
    del client.headers["x-csrf-token"]
    assert client.post("/reveal", content="pin=1").status_code == 403
