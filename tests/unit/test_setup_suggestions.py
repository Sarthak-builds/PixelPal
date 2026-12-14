from pathlib import Path

from pixelpal.setup.suggestions import Suggestion, is_cloud_synced, suggest_folders


def test_suggestions_list_only_folders_that_exist_when_some_are_missing() -> None:
    pictures = Path("P")
    present = {pictures, pictures / "Screenshots"}
    found = suggest_folders(pictures, is_dir=lambda p: p in present)
    assert found == [
        Suggestion("Pictures", pictures),
        Suggestion("Screenshots", pictures / "Screenshots"),
    ]


def test_suggestions_are_empty_when_nothing_exists() -> None:
    assert suggest_folders(Path("P"), is_dir=lambda p: False) == []


def test_onedrive_folder_is_cloud_synced_when_a_part_starts_with_onedrive() -> None:
    assert is_cloud_synced(Path("C:/Users/a/OneDrive/Pictures"))
    assert is_cloud_synced(Path("C:/Users/a/OneDrive - Work/Pictures"))
    assert not is_cloud_synced(Path("D:/Photos"))
