from pathlib import Path

from pixelpal.setup.state import Step
from pixelpal.setup.store import SetupStore


def test_update_merges_values_and_keeps_the_step(tmp_path: Path) -> None:
    store = SetupStore(tmp_path / "config.toml")
    store.set_step(Step.FOLDERS)
    store.update(source_folders=["D:/a"])
    store.update(page_size=30)
    assert store.values() == {"source_folders": ["D:/a"], "page_size": 30}
    assert store.step() is Step.FOLDERS


def test_set_step_keeps_the_values(tmp_path: Path) -> None:
    store = SetupStore(tmp_path / "config.toml")
    store.update(page_size=30)
    store.set_step(Step.RECOVERY)
    assert store.values() == {"page_size": 30} and store.step() is Step.RECOVERY


def test_values_are_empty_when_file_is_missing(tmp_path: Path) -> None:
    store = SetupStore(tmp_path / "none.toml")
    assert store.values() == {} and store.step() is None


def test_update_creates_the_folder_when_missing(tmp_path: Path) -> None:
    store = SetupStore(tmp_path / "deep" / "config.toml")
    store.update(page_size=1)
    assert (tmp_path / "deep" / "config.toml").exists()
