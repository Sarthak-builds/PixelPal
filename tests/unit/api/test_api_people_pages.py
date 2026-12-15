from pathlib import Path

from fastapi.testclient import TestClient
from seed import add_person_with_face, add_photo, h

from pixelpal.api.state import AppState


def test_people_wall_lists_unnamed_people_first_when_some_have_names(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    add_person_with_face(state, tmp_path, 1, name="Asha")
    add_person_with_face(state, tmp_path, 2)
    page = client.get("/people").text
    assert "Who is this?" in page and "People you named" in page
    assert page.index("Who is this?") < page.index("Asha")


def test_people_wall_shows_face_and_photo_counts_when_person_has_faces(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    add_person_with_face(state, tmp_path, 1, name="Asha")
    assert "1 faces in 1 photos" in client.get("/people").text


def test_people_wall_shows_empty_state_when_no_faces_exist(client: TestClient) -> None:
    assert "No people yet" in client.get("/people").text


def test_person_page_shows_name_faces_photos_and_forms_when_person_exists(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    photo = add_person_with_face(state, tmp_path, 1, name="Asha")
    add_person_with_face(state, tmp_path, 2, name="Ravi")
    page = client.get("/people/1").text
    assert "Asha" in page and f"/face/{photo}/0" in page and f"/thumb/{photo}" in page
    assert 'hx-post="/people/1/rename"' in page and "Merge into" in page and "Ravi" in page


def test_person_page_gives_404_when_person_is_unknown(client: TestClient) -> None:
    assert client.get("/people/99").status_code == 404


def test_person_page_pages_through_photos_when_there_are_more_than_one_page(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    add_person_with_face(state, tmp_path, 1, name="Asha")
    state.settings.page_size = 1  # a page holds 2 photos
    for n in (2, 3):
        photo = add_photo(state, h(100 + n), tmp_path)  # extra photos of person 1
        assert photo.exists()
        state.writer.submit(
            lambda c, n=n: c.execute(
                "insert into faces values (?, 0, 1, 1, 10, 10, 0.9, 64, 0.8, 1, x'00', ?, 't')",
                (h(100 + n), "2026-12-14T12:00:00Z"),
            )
        ).result()
        state.writer.submit(
            lambda c, n=n: c.execute(
                "insert into face_assignments values (?, 0, 1, 'model', 0.9, 0, ?)",
                (h(100 + n), "2026-12-14T12:00:00Z"),
            )
        ).result()
    assert "Older" in client.get("/people/1").text
    assert "Newer" in client.get("/people/1?offset=2").text


def test_photos_page_lists_photos_newest_first_when_library_has_photos(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    add_photo(state, h(1), tmp_path, taken="2026-01-01T10:00:00Z")
    add_photo(state, h(2), tmp_path, taken="2026-06-01T10:00:00Z")
    page = client.get("/photos").text
    assert page.index(h(2)) < page.index(h(1)) and "of 2" in page


def test_photos_page_shows_empty_state_when_library_is_empty(client: TestClient) -> None:
    assert "No photos yet" in client.get("/photos").text
