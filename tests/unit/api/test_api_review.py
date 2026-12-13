"""Web review queue: one open item at a time, answers go through the same memory code as the CLI."""

import json

from fastapi.testclient import TestClient
from seed import STAMP

from pixelpal.api.state import AppState


def add_person(state: AppState) -> int:
    def work(conn):  # noqa: ANN001, ANN202
        cur = conn.execute(
            "insert into persons (display_name, visible, origin, recorded_at)"
            " values (null, 1, 'model', ?)",
            (STAMP,),
        )
        return cur.lastrowid

    return int(state.writer.submit(work).result())


def add_merge_item(state: AppState, person_a: int, person_b: int) -> int:
    payload = json.dumps({"person_a": person_a, "person_b": person_b})

    def work(conn):  # noqa: ANN001, ANN202
        cur = conn.execute(
            "insert into review_items (kind, dedupe_key, payload, created_at)"
            " values ('merge', ?, ?, ?)",
            (f"{person_a}:{person_b}", payload, STAMP),
        )
        return cur.lastrowid

    return int(state.writer.submit(work).result())


def two_open_items(state: AppState) -> tuple[int, int]:
    first = add_merge_item(state, add_person(state), add_person(state))
    second = add_merge_item(state, add_person(state), add_person(state))
    return first, second


def snapshot(state: AppState) -> list[list[tuple[object, ...]]]:
    def work(conn):  # noqa: ANN001, ANN202
        return [
            conn.execute("select * from review_items order by id").fetchall(),
            conn.execute("select * from corrections order by id").fetchall(),
        ]

    return [[tuple(r) for r in table] for table in state.writer.submit(work).result()]


def test_one_item_shown_when_open_items_exist(client: TestClient, state: AppState) -> None:
    two_open_items(state)
    body = client.get("/review").text
    assert body.count("[merge]") == 1
    assert "2 open" in body


def test_no_change_when_skip_chosen(client: TestClient, state: AppState) -> None:
    first, _ = two_open_items(state)
    before = snapshot(state)
    r = client.post(f"/review/{first}/answer", data={"choice": "skip"})
    assert r.status_code == 200
    assert snapshot(state) == before


def test_next_item_shown_when_skipped(client: TestClient, state: AppState) -> None:
    first, second = two_open_items(state)
    rows = state.writer.submit(
        lambda conn: conn.execute(
            "select id, payload from review_items where id = ?", (second,)
        ).fetchall()
    ).result()
    payload = json.loads(rows[0][1])
    body = client.post(f"/review/{first}/answer", data={"choice": "skip"}).text
    assert f"person {payload['person_a']} and person {payload['person_b']}" in body


def test_yes_answers_item_when_posted(client: TestClient, state: AppState) -> None:
    first, _ = two_open_items(state)
    r = client.post(f"/review/{first}/answer", data={"choice": "yes"})
    assert r.status_code == 200
    assert "result-line" in r.text
    rows = state.writer.submit(
        lambda conn: conn.execute(
            "select status, answer from review_items where id = ?", (first,)
        ).fetchall()
    ).result()
    assert [tuple(r) for r in rows] == [("answered", "yes")]


def test_post_needs_csrf(client: TestClient, state: AppState) -> None:
    first, _ = two_open_items(state)
    client.headers.pop("x-csrf-token")
    r = client.post(f"/review/{first}/answer", data={"choice": "yes"})
    assert r.status_code == 403


def test_empty_state_when_no_items(client: TestClient) -> None:
    body = client.get("/review").text
    assert 'class="empty"' in body
    assert "Nothing to review." in body


def test_unknown_item_gives_error_fragment(client: TestClient, state: AppState) -> None:
    two_open_items(state)
    r = client.post("/review/999/answer", data={"choice": "yes"})
    assert r.status_code == 404
    assert 'class="error"' in r.text
