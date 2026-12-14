from pathlib import Path

from conftest import Wizard

from pixelpal.setup.state import Step


def _at_folders(wizard: Wizard) -> None:
    wizard.ctx.store.set_step(Step.FOLDERS)


def _folder(tmp_path: Path, name: str) -> Path:
    folder = tmp_path / name
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def test_add_folder_saves_to_config_when_picker_returns_a_path(
    wizard: Wizard, tmp_path: Path
) -> None:
    _at_folders(wizard)
    photos = _folder(tmp_path, "Photos")
    wizard.picker.queue.append(photos)
    r = wizard.client.post("/setup/folders/add")
    assert r.status_code == 200
    assert wizard.ctx.settings().source_folders == [photos]


def test_add_does_nothing_when_picker_is_cancelled(wizard: Wizard) -> None:
    _at_folders(wizard)
    r = wizard.client.post("/setup/folders/add")
    assert r.status_code == 200
    assert "No folder chosen" in r.text
    assert wizard.ctx.settings().source_folders == []


def test_duplicate_folder_is_not_added_twice(wizard: Wizard, tmp_path: Path) -> None:
    _at_folders(wizard)
    photos = _folder(tmp_path, "Photos")
    wizard.picker.queue.extend([photos, photos])
    wizard.client.post("/setup/folders/add")
    wizard.client.post("/setup/folders/add")
    assert wizard.ctx.settings().source_folders == [photos]


def test_nested_folder_is_refused(wizard: Wizard, tmp_path: Path) -> None:
    _at_folders(wizard)
    parent = _folder(tmp_path, "Photos")
    child = _folder(parent, "2024")
    wizard.picker.queue.extend([parent, child])
    wizard.client.post("/setup/folders/add")
    r = wizard.client.post("/setup/folders/add")
    assert r.status_code == 200
    assert wizard.ctx.settings().source_folders == [parent]


def test_remove_folder_by_index(wizard: Wizard, tmp_path: Path) -> None:
    _at_folders(wizard)
    first = _folder(tmp_path, "Photos")
    second = _folder(tmp_path, "Camera")
    wizard.picker.queue.extend([first, second])
    wizard.client.post("/setup/folders/add")
    wizard.client.post("/setup/folders/add")
    r = wizard.client.post("/setup/folders/remove", data={"index": "0"})
    assert r.status_code == 200
    assert wizard.ctx.settings().source_folders == [second]


def test_next_needs_at_least_one_folder(wizard: Wizard) -> None:
    _at_folders(wizard)
    r = wizard.client.post("/setup/folders/next")
    assert r.status_code == 422
    assert "Choose at least one folder" in r.text
    assert wizard.ctx.store.step() is Step.FOLDERS


def test_next_advances_when_a_folder_exists(wizard: Wizard, tmp_path: Path) -> None:
    _at_folders(wizard)
    wizard.picker.queue.append(_folder(tmp_path, "Photos"))
    wizard.client.post("/setup/folders/add")
    r = wizard.client.post("/setup/folders/next", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/setup/location"
    assert wizard.ctx.store.step() is Step.LOCATION


def test_page_is_blocked_before_its_step(wizard: Wizard) -> None:
    wizard.ctx.store.set_step(Step.WELCOME)
    r = wizard.client.get("/setup/folders", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/setup/welcome"


def _offer(wizard: Wizard, tmp_path: Path, *names: str) -> list[Path]:
    from pixelpal.setup.suggestions import Suggestion

    paths = [tmp_path / name for name in names]
    for path in paths:
        path.mkdir(parents=True, exist_ok=True)
    wizard.ctx.suggest = lambda: [Suggestion(p.name, p) for p in paths]
    wizard.ctx.store.set_step(Step.FOLDERS)
    return paths


def test_suggested_folder_is_added_by_index_when_offered(wizard: Wizard, tmp_path: Path) -> None:
    paths = _offer(wizard, tmp_path, "Screenshots", "Camera Roll")
    r = wizard.client.post("/setup/folders/add-suggested", content="index=1")
    assert r.status_code == 200
    assert wizard.ctx.settings().source_folders == [paths[1]]


def test_added_suggestion_is_not_offered_again_when_already_chosen(
    wizard: Wizard, tmp_path: Path
) -> None:
    _offer(wizard, tmp_path, "Screenshots", "Camera Roll")
    wizard.client.post("/setup/folders/add-suggested", content="index=0")
    page = wizard.client.get("/setup/folders").text
    assert "Add Camera Roll" in page and "Add Screenshots" not in page


def test_suggested_index_is_refused_when_out_of_range(wizard: Wizard, tmp_path: Path) -> None:
    _offer(wizard, tmp_path, "Screenshots")
    r = wizard.client.post("/setup/folders/add-suggested", content="index=7")
    assert "not in the list" in r.text and wizard.ctx.settings().source_folders == []


def test_suggestions_ignore_a_path_sent_by_the_page(wizard: Wizard, tmp_path: Path) -> None:
    _offer(wizard, tmp_path, "Screenshots")
    wizard.client.post("/setup/folders/add-suggested", content=f"index=0&path={tmp_path / 'Other'}")
    assert wizard.ctx.settings().source_folders == [tmp_path / "Screenshots"]


def test_onedrive_folder_gets_a_warning_when_added(wizard: Wizard, tmp_path: Path) -> None:
    paths = _offer(wizard, tmp_path, "OneDrive")
    wizard.client.post("/setup/folders/remove", content="index=0")
    r = wizard.client.post("/setup/folders/add-suggested", content="index=0")
    assert "OneDrive" in r.text and wizard.ctx.settings().source_folders == [paths[0]]
