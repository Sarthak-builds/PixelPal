from collections.abc import Iterator
from pathlib import Path

import pytest
from conftest import BASE, Wizard
from fastapi.testclient import TestClient

from pixelpal.api.gateway import Gateway, make_main_builder
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.setup.state import Step, initialise


@pytest.fixture
def app(wizard: Wizard, tmp_path: Path) -> Iterator[tuple[Wizard, TestClient]]:
    """The main app after setup is finished, signed in."""
    wizard.ctx.store.update(db_path=str(tmp_path / "data" / "pixelpal.db"))
    initialise(wizard.ctx.settings(), wizard.keys)
    wizard.ctx.store.set_step(Step.FINISHED)
    gateway = Gateway(wizard.ctx, make_main_builder(lambda: wizard.ctx.hmac_store, FakeEmbedder))
    client = TestClient(gateway, base_url=BASE)
    token = wizard.ctx.registry.new_launch_token()
    assert client.get(f"/auth?token={token}", follow_redirects=False).status_code == 303
    client.headers["x-csrf-token"] = wizard.ctx.registry.sessions[client.cookies["pp_session"]]
    yield wizard, client
    gateway.close()


def folder(tmp_path: Path, name: str) -> Path:
    path = tmp_path / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def test_folders_page_lists_chosen_folders_when_setup_is_finished(
    app: tuple[Wizard, TestClient], tmp_path: Path
) -> None:
    wizard, client = app
    photos = folder(tmp_path, "Photos")
    wizard.ctx.store.update(source_folders=[str(photos)])

    r = client.get("/folders")

    assert r.status_code == 200 and str(photos) in r.text


def test_add_folder_saves_to_config_when_picker_returns_a_path(
    app: tuple[Wizard, TestClient], tmp_path: Path
) -> None:
    wizard, client = app
    photos = folder(tmp_path, "Photos")
    wizard.picker.queue.append(photos)

    r = client.post("/folders/add")

    assert r.status_code == 200
    assert wizard.ctx.settings().source_folders == [photos]


def test_add_refuses_duplicate_when_folder_is_already_listed(
    app: tuple[Wizard, TestClient], tmp_path: Path
) -> None:
    wizard, client = app
    photos = folder(tmp_path, "Photos")
    wizard.picker.queue.extend([photos, photos])

    client.post("/folders/add")
    client.post("/folders/add")

    assert wizard.ctx.settings().source_folders == [photos]


def test_add_refuses_nested_folder_when_parent_is_listed(
    app: tuple[Wizard, TestClient], tmp_path: Path
) -> None:
    wizard, client = app
    parent = folder(tmp_path, "Photos")
    child = folder(parent, "2024")
    wizard.picker.queue.extend([parent, child])

    client.post("/folders/add")
    client.post("/folders/add")

    assert wizard.ctx.settings().source_folders == [parent]


def test_remove_folder_by_index_and_keep_the_other(
    app: tuple[Wizard, TestClient], tmp_path: Path
) -> None:
    wizard, client = app
    first, second = folder(tmp_path, "Photos"), folder(tmp_path, "Camera")
    wizard.ctx.store.update(source_folders=[str(first), str(second)])

    client.post("/folders/remove", data={"index": "0"})

    assert wizard.ctx.settings().source_folders == [second]


def test_remove_keeps_list_when_index_is_bad(
    app: tuple[Wizard, TestClient], tmp_path: Path
) -> None:
    wizard, client = app
    photos = folder(tmp_path, "Photos")
    wizard.ctx.store.update(source_folders=[str(photos)])

    r = client.post("/folders/remove", data={"index": "7"})

    assert "not in the list" in r.text
    assert wizard.ctx.settings().source_folders == [photos]


def test_scan_starts_the_worker_when_scan_now_is_pressed(
    app: tuple[Wizard, TestClient], tmp_path: Path
) -> None:
    wizard, client = app
    wizard.ctx.store.update(source_folders=[str(folder(tmp_path, "Photos"))])

    r = client.post("/folders/scan")

    assert r.status_code == 200
    assert wizard.ctx.worker.status().state == "running"


def test_scan_refuses_when_no_folder_is_listed(app: tuple[Wizard, TestClient]) -> None:
    wizard, client = app

    r = client.post("/folders/scan")

    assert "Add a folder first" in r.text
    assert wizard.ctx.worker.status().state == "idle"


def test_folders_page_needs_a_session_when_no_cookie(
    app: tuple[Wizard, TestClient],
) -> None:
    _, client = app

    anonymous = TestClient(client.app, base_url=BASE)

    assert anonymous.get("/folders", follow_redirects=False).status_code in (303, 401, 403)
