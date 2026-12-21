"""Undo and the pickers for split, assign, not-this-person and set-place (ticket 8.5)."""

import re
from pathlib import Path

from fastapi.testclient import TestClient
from seed import STAMP, add_photo, h
from test_api_people import query, seed_person

from pixelpal.api.state import AppState
from pixelpal.memory.corrections import apply_correction


def add_face(state: AppState, tmp_path: Path, photo: int, index: int = 0) -> str:
    """A photo with one detected face row, so a face key like '<hash>:0' resolves."""
    content_hash = h(photo)
    if not query(state, "select 1 from photos where content_hash = ?", (content_hash,)):
        add_photo(state, content_hash, tmp_path)

    def work(conn):  # noqa: ANN001, ANN202
        conn.execute(
            "insert into faces values (?, ?, 0, 0, 10, 10, 0.9, 40, 0.9, 1, x'00', ?, 'fake')",
            (content_hash, index, STAMP),
        )

    state.writer.submit(work).result()
    return f"{content_hash}:{index}"


def assign(state: AppState, face: str, person: int) -> None:
    apply_correction(state.writer, "assign_face", face=tuple_of(face), person_id=person)


def tuple_of(face: str) -> tuple[str, int]:
    content_hash, _, index = face.rpartition(":")
    return content_hash, int(index)


def undo_url(body: str) -> str:
    found = re.search(r'hx-post="(/corrections/\d+/undo)"', body)
    assert found, body
    return found.group(1)


def test_undo_restores_name_when_posted(client: TestClient, state: AppState) -> None:
    person = seed_person(state, "Asha")
    done = client.post(f"/people/{person}/rename", data={"display_name": "Anu"})

    r = client.post(undo_url(done.text))

    assert r.status_code == 200 and "result-line ok" in r.text
    assert query(state, "select display_name from persons where id = ?", (person,)) == [("Asha",)]


def test_undo_needs_csrf(client: TestClient, state: AppState) -> None:
    person = seed_person(state, "Asha")
    done = client.post(f"/people/{person}/rename", data={"display_name": "Anu"})

    r = client.post(undo_url(done.text), headers={"x-csrf-token": ""})

    assert r.status_code == 403
    assert query(state, "select display_name from persons where id = ?", (person,)) == [("Anu",)]


def test_undo_refused_when_op_is_merge(client: TestClient, state: AppState) -> None:
    source, target = seed_person(state, "A"), seed_person(state, "B")
    done = client.post("/people/merge", data={"source": source, "target": target, "confirm": "yes"})

    assert "/undo" not in done.text
    r = client.post("/corrections/1/undo")
    assert r.status_code == 422 and "result-line error" in r.text


def test_split_moves_faces_when_posted(client: TestClient, state: AppState, tmp_path: Path) -> None:
    person = seed_person(state, "Asha")
    faces = [add_face(state, tmp_path, n) for n in (1, 2, 3)]
    for face in faces:
        assign(state, face, person)

    r = client.post(f"/people/{person}/split", data={"faces": faces[:2]})

    assert r.status_code == 200 and "result-line ok" in r.text
    left = query(state, "select count(*) from face_assignments where person_id = ?", (person,))
    assert left == [(1,)]


def test_split_refused_when_face_belongs_to_other_person(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    person, other = seed_person(state, "Asha"), seed_person(state, "Ben")
    face = add_face(state, tmp_path, 1)
    assign(state, face, other)

    r = client.post(f"/people/{person}/split", data={"faces": [face]})

    assert r.status_code == 422 and "result-line error" in r.text


def test_assign_sets_person_when_posted(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    person = seed_person(state, "Asha")
    face = add_face(state, tmp_path, 1)
    content_hash, index = tuple_of(face)

    r = client.post(f"/faces/{content_hash}/{index}/assign", data={"person_id": person})

    assert r.status_code == 200 and "result-line ok" in r.text
    got = query(
        state, "select person_id from face_assignments where content_hash = ?", (content_hash,)
    )
    assert got == [(person,)]


def test_not_this_person_cuts_link_when_posted(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    person = seed_person(state, "Asha")
    face = add_face(state, tmp_path, 1)
    assign(state, face, person)
    content_hash, index = tuple_of(face)

    r = client.post(f"/faces/{content_hash}/{index}/not", data={"person_id": person})

    assert r.status_code == 200 and "result-line ok" in r.text
    assert query(state, "select count(*) from face_assignments") == [(0,)]


def test_assign_refused_when_person_is_missing(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    content_hash, index = tuple_of(add_face(state, tmp_path, 1))

    r = client.post(f"/faces/{content_hash}/{index}/assign", data={"person_id": "999"})

    assert r.status_code == 422 and "result-line error" in r.text


def test_place_set_when_posted(client: TestClient, state: AppState, tmp_path: Path) -> None:
    add_photo(state, h(1), tmp_path)

    r = client.post(f"/photos/{h(1)}/place", data={"name": "Cafe Z"})

    assert r.status_code == 200 and "result-line ok" in r.text
    assert query(state, "select op from corrections") == [("set_place",)]


def test_person_page_lists_face_photos_when_person_has_faces(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    person = seed_person(state, "Asha")
    face = add_face(state, tmp_path, 1)
    assign(state, face, person)

    body = client.get(f"/people/{person}").text

    assert f"/thumb/{h(1)}" in body and f"/people/{person}/split" in body


def test_person_page_gives_404_when_person_is_missing(client: TestClient) -> None:
    assert client.get("/people/999").status_code == 404


def test_split_ignores_duplicates_when_face_ticked_twice(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    person = seed_person(state, "Asha")
    face = add_face(state, tmp_path, 1)
    assign(state, face, person)

    r = client.post(f"/people/{person}/split", data={"faces": [face, face]})

    assert r.status_code == 200 and "Moved 1 faces" in r.text


def test_undo_gives_422_when_newer_correction_exists(client: TestClient, state: AppState) -> None:
    person = seed_person(state, "Asha")
    first = client.post(f"/people/{person}/rename", data={"display_name": "B"})
    client.post(f"/people/{person}/rename", data={"display_name": "C"})

    r = client.post(undo_url(first.text))

    assert r.status_code == 422 and "newer" in r.text
