"""Undo button and route: one inverse correction row per click (ADR 0013)."""

import re

from fastapi.testclient import TestClient
from test_api_people import query, seed_person

from pixelpal.api.state import AppState
from pixelpal.memory.corrections import apply_correction_conn


def undo_url(body: str) -> str:
    found = re.search(r'hx-post="(/corrections/\d+/undo)"', body)
    assert found, body
    return found.group(1)


def test_undo_restores_name_when_posted(client: TestClient, state: AppState) -> None:
    person = seed_person(state, "Asha")
    done = client.post(f"/people/{person}/rename", data={"display_name": "Anu"})

    r = client.post(undo_url(done.text))

    assert r.status_code == 200 and "result-line ok" in r.text
    assert "next index run" in r.text
    assert query(state, "select display_name from persons where id = ?", (person,)) == [("Asha",)]


def test_undo_drops_alias_when_alias_added(client: TestClient, state: AppState) -> None:
    person = seed_person(state, "Asha")
    done = client.post(f"/people/{person}/alias", data={"alias": "Ash"})

    r = client.post(undo_url(done.text))

    assert r.status_code == 200
    assert query(state, "select count(*) from person_aliases") == [(0,)]


def test_undo_needs_csrf(client: TestClient, state: AppState) -> None:
    person = seed_person(state, "Asha")
    done = client.post(f"/people/{person}/rename", data={"display_name": "Anu"})

    r = client.post(undo_url(done.text), headers={"x-csrf-token": ""})

    assert r.status_code == 403
    assert query(state, "select display_name from persons where id = ?", (person,)) == [("Anu",)]


def test_undo_button_missing_when_op_is_merge(client: TestClient, state: AppState) -> None:
    source, target = seed_person(state, "A"), seed_person(state, "B")

    done = client.post("/people/merge", data={"source": source, "target": target, "confirm": "yes"})

    assert done.status_code == 200 and "/undo" not in done.text


def test_undo_refused_when_op_is_merge(client: TestClient, state: AppState) -> None:
    source, target = seed_person(state, "A"), seed_person(state, "B")
    client.post("/people/merge", data={"source": source, "target": target, "confirm": "yes"})

    r = client.post("/corrections/1/undo")

    assert r.status_code == 422 and "result-line error" in r.text


def test_undo_gives_422_when_newer_correction_exists(client: TestClient, state: AppState) -> None:
    person = seed_person(state, "Asha")
    first = client.post(f"/people/{person}/rename", data={"display_name": "B"})
    client.post(f"/people/{person}/rename", data={"display_name": "C"})

    r = client.post(undo_url(first.text))

    assert r.status_code == 422 and "newer" in r.text


def test_undo_gives_422_when_correction_is_unknown(client: TestClient) -> None:
    r = client.post("/corrections/999/undo")

    assert r.status_code == 422 and "does not exist" in r.text


def test_undo_says_face_stays_unassigned_when_op_is_not_this_person(
    client: TestClient, state: AppState
) -> None:
    person = seed_person(state, "Asha")
    done = client.post(f"/people/{person}/rename", data={"display_name": "Anu"})
    assert done.status_code == 200
    blocked = state.writer.submit(
        lambda c: apply_correction_conn(
            c, "not_this_person", now="2026-01-01T00:00:00Z", face=("h1", 0), person_id=person
        )
    ).result()

    r = client.post(f"/corrections/{blocked}/undo")

    assert r.status_code == 200
    assert "stays unassigned until the next index run" in r.text
