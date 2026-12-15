"""People page: listing and corrections sent from HTMX forms (ticket 8.5)."""

from fastapi.testclient import TestClient
from seed import h

from pixelpal.api.state import AppState

STAMP = "2026-12-14T12:00:00Z"


def seed_person(state: AppState, name: str | None, faces: int = 0) -> int:
    """A visible owner person with `faces` face rows, through the writer like the app does."""

    def work(conn):  # noqa: ANN001, ANN202
        cursor = conn.execute(
            "insert into persons (display_name, visible, origin, recorded_at)"
            " values (?, 1, 'user', ?)",
            (name, STAMP),
        )
        person_id = cursor.lastrowid
        for index in range(faces):
            conn.execute(
                "insert into face_assignments (content_hash, face_index, person_id,"
                " assign_source, assigned_at) values (?, ?, ?, 'model', ?)",
                (h(100 + person_id), index, person_id, STAMP),
            )
        return person_id

    return state.writer.submit(work).result()


def query(state: AppState, sql: str, params: tuple[object, ...] = ()) -> list[tuple[object, ...]]:
    return state.writer.submit(lambda conn: conn.execute(sql, params).fetchall()).result()


def test_rename_updates_person_when_posted(client: TestClient, state: AppState) -> None:
    person = seed_person(state, None)
    r = client.post(f"/people/{person}/rename", data={"display_name": "Asha"})
    assert r.status_code == 200 and "result-line ok" in r.text
    assert query(state, "select display_name from persons where id = ?", (person,)) == [("Asha",)]


def test_alias_added_when_posted(client: TestClient, state: AppState) -> None:
    person = seed_person(state, "Asha")
    r = client.post(f"/people/{person}/alias", data={"alias": "Ash"})
    assert r.status_code == 200 and "result-line ok" in r.text
    assert query(state, "select alias from person_aliases where person_id = ?", (person,)) == [
        ("Ash",)
    ]


def test_merge_needs_csrf(client: TestClient, state: AppState) -> None:
    source, target = seed_person(state, "Asha"), seed_person(state, "Asha K")
    r = client.post(
        "/people/merge",
        data={"source": source, "target": target, "confirm": "yes"},
        headers={"x-csrf-token": ""},
    )
    assert r.status_code == 403
    assert query(state, "select merged_into from persons where id = ?", (source,)) == [(None,)]


def test_merge_refused_without_confirm(client: TestClient, state: AppState) -> None:
    source, target = seed_person(state, "Asha"), seed_person(state, "Asha K")
    r = client.post("/people/merge", data={"source": source, "target": target})
    assert r.status_code == 422 and "result-line error" in r.text
    assert query(state, "select merged_into from persons where id = ?", (source,)) == [(None,)]


def test_merge_preview_shows_names_and_counts_when_not_confirmed(
    client: TestClient, state: AppState
) -> None:
    source = seed_person(state, "Asha", faces=2)
    target = seed_person(state, "Asha K", faces=5)
    r = client.post("/people/merge", data={"source": source, "target": target})
    assert "Asha" in r.text and "Asha K" in r.text
    assert "2 faces" in r.text and "5 faces" in r.text


def test_bad_input_gives_422_error_fragment(client: TestClient, state: AppState) -> None:
    person = seed_person(state, "Asha")
    cases = [
        (f"/people/{person}/rename", {"display_name": "   "}),
        (f"/people/{person}/alias", {"alias": ""}),
        ("/people/merge", {"source": "abc", "target": str(person), "confirm": "yes"}),
        ("/people/merge", {"source": str(person), "target": "9999", "confirm": "yes"}),
    ]
    for url, data in cases:
        r = client.post(url, data=data)
        assert r.status_code == 422, url
        assert "result-line error" in r.text, url


def test_page_lists_people_with_counts(client: TestClient, state: AppState) -> None:
    seed_person(state, "Asha", faces=2)
    r = client.get("/people")
    assert r.status_code == 200
    assert "Asha" in r.text
    assert "2 faces in" in r.text  # the People wall shows the face count
