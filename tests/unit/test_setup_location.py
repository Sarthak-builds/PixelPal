"""Ticket 12.3: data folder check. Uses a fake DiskProbe, so no real disk is read."""

from pathlib import Path

import pytest

from pixelpal.setup.location import DriveKind, check_location

GB = 1024**3
FOLDER = Path("D:/pixelpal-data/PixelPal")


class FakeProbe:
    """Fake DiskProbe: the test sets every answer."""

    def __init__(
        self, *, free_gb: float = 50.0, writable: bool = True, kind: DriveKind = "fixed"
    ) -> None:
        self._free_bytes = int(free_gb * GB)
        self._writable = writable
        self._kind = kind

    def free_bytes(self, path: Path) -> int:
        return self._free_bytes

    def can_write(self, folder: Path) -> bool:
        return self._writable

    def exists(self, path: Path) -> bool:
        return True

    def drive_kind(self, path: Path) -> DriveKind:
        return self._kind


def test_ok_when_space_and_writable() -> None:
    result = check_location(FOLDER, min_free_gb=10, probe=FakeProbe(free_gb=50))

    assert result.ok is True
    assert result.enough_space is True
    assert result.writable is True
    assert result.problems == ()


def test_problem_when_free_space_is_low() -> None:
    result = check_location(FOLDER, min_free_gb=10, probe=FakeProbe(free_gb=4.0))

    assert result.enough_space is False
    assert result.ok is False
    assert result.problems == ("Not enough free space: 4.0 GB free, 10 GB needed.",)


def test_problem_when_folder_is_not_writable() -> None:
    result = check_location(FOLDER, min_free_gb=10, probe=FakeProbe(writable=False))

    assert result.writable is False
    assert result.ok is False
    assert "The data folder cannot be written to." in result.problems


@pytest.mark.parametrize(
    ("kind", "expected"),
    [("removable", True), ("network", True), ("fixed", False), ("other", False)],
)
def test_flag_when_drive_is_removable_or_network(kind: DriveKind, expected: bool) -> None:
    result = check_location(FOLDER, min_free_gb=10, probe=FakeProbe(kind=kind))

    assert result.is_network_or_removable is expected


def test_problems_hold_no_path_text() -> None:
    folder = Path("D:/secret-folder-name/PixelPal")
    result = check_location(folder, min_free_gb=10, probe=FakeProbe(free_gb=1, writable=False))

    assert result.problems
    for message in result.problems:
        assert "secret-folder-name" not in message
        assert "D:" not in message


def test_free_gb_is_rounded_to_one_decimal() -> None:
    result = check_location(FOLDER, min_free_gb=10, probe=FakeProbe(free_gb=4.26))

    assert result.free_gb == 4.3
