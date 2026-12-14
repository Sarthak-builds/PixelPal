from pathlib import Path

from fastapi.testclient import TestClient
from seed import add_photo, h, jpeg

from pixelpal.api.state import AppState

STAMP = "2026-12-14T12:00:00Z"


def _person_with_face(state: AppState, folder: Path, n: int, *, sensitive: bool = False) -> str:
    content_hash = h(n)
    add_photo(state, content_hash, folder, sensitive=sensitive)

    def work(conn):  # noqa: ANN001, ANN202
        conn.execute(
            "insert into persons (id, display_name, visible, origin, recorded_at)"
            " values (?, ?, 1, 'model', ?)",
            (n, None, STAMP),
        )
        conn.execute(
            "insert into faces values (?, 0, 1, 1, 10, 10, 0.9, 64, 0.8, 1, ?, ?, 'test-model')",
            (content_hash, jpeg(size=48), STAMP),
        )
        conn.execute(
            "insert into face_assignments values (?, 0, ?, 'model', 0.9, 0, ?)",
            (content_hash, n, STAMP),
        )

    state.writer.submit(work).result()
    return content_hash


def test_people_page_shows_example_faces_when_person_has_faces(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    content_hash = _person_with_face(state, tmp_path, 1)
    page = client.get("/people").text
    assert f"/face/{content_hash}/0" in page


def test_face_crop_is_served_when_photo_is_not_a_document(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    content_hash = _person_with_face(state, tmp_path, 1)
    r = client.get(f"/face/{content_hash}/0")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"


def test_face_crop_is_refused_when_photo_is_a_document(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    content_hash = _person_with_face(state, tmp_path, 2, sensitive=True)
    assert client.get(f"/face/{content_hash}/0").status_code == 404


def test_document_photo_faces_are_not_listed_when_page_is_built(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    content_hash = _person_with_face(state, tmp_path, 3, sensitive=True)
    assert f"/face/{content_hash}" not in client.get("/people").text


def test_face_route_gives_404_when_id_is_malformed(client: TestClient) -> None:
    assert client.get("/face/not-a-hash/0").status_code == 404
    assert client.get(f"/face/{h(1)}/-1").status_code == 404
    assert client.get(f"/face/{h(1)}/abc").status_code == 422


def test_review_card_shows_example_faces_when_item_is_a_merge(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    first = _person_with_face(state, tmp_path, 1)
    second = _person_with_face(state, tmp_path, 2)
    payload = '{"person_a": 1, "person_b": 2}'

    def work(conn):  # noqa: ANN001, ANN202
        conn.execute(
            "insert into review_items (kind, dedupe_key, payload, status, created_at)"
            " values (?, ?, ?, 'open', ?)",
            ("merge", "1-2", payload, STAMP),
        )

    state.writer.submit(work).result()
    page = client.get("/review").text
    assert f"/face/{first}/0" in page and f"/face/{second}/0" in page


def _face_owner(state: AppState, content_hash: str) -> int | None:
    sql = "select person_id from face_assignments where content_hash = ? and face_index = 0"
    row = state.writer.submit(lambda c: c.execute(sql, (content_hash,)).fetchone()).result()
    return None if row is None else int(row[0])


def test_editor_opens_for_a_face_when_ids_are_valid(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    content_hash = _person_with_face(state, tmp_path, 1)
    _person_with_face(state, tmp_path, 2)
    r = client.get(f"/people/face/edit?hash={content_hash}&index=0&owner=1")
    assert r.status_code == 200 and "Move face" in r.text and "Person 2" in r.text


def test_editor_refuses_a_malformed_face_id(client: TestClient) -> None:
    assert client.get("/people/face/edit?hash=zzz&index=0&owner=1").status_code == 422


def test_face_moves_to_another_person_when_posted(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    first = _person_with_face(state, tmp_path, 1)
    _person_with_face(state, tmp_path, 2)
    r = client.post("/people/face/move", content=f"hash={first}&index=0&person_id=2")
    assert r.status_code == 204 and r.headers["hx-refresh"] == "true"
    assert _face_owner(state, first) == 2


def test_face_gets_a_new_person_when_new_is_chosen(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    first = _person_with_face(state, tmp_path, 1)
    r = client.post("/people/face/move", content=f"hash={first}&index=0&person_id=new")
    assert r.status_code == 204
    assert _face_owner(state, first) not in (None, 1)


def test_face_is_unlinked_when_not_this_person_is_posted(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    first = _person_with_face(state, tmp_path, 1)
    r = client.post("/people/face/unlink", content=f"hash={first}&index=0&owner=1")
    assert r.status_code == 204 and _face_owner(state, first) is None


def test_move_is_refused_when_person_does_not_exist(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    first = _person_with_face(state, tmp_path, 1)
    r = client.post("/people/face/move", content=f"hash={first}&index=0&person_id=99")
    assert r.status_code == 422 and _face_owner(state, first) == 1


def test_face_post_needs_csrf_when_header_is_missing(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    first = _person_with_face(state, tmp_path, 1)
    del client.headers["x-csrf-token"]
    assert (
        client.post("/people/face/move", content=f"hash={first}&index=0&person_id=new").status_code
        == 403
    )
