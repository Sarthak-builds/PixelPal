"""Data folder check: free space, write access, and drive kind.

Only OsDiskProbe touches the OS. The check reads the disk through DiskProbe,
so the tests can pass a fake.
"""

import ctypes
import os
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from pixelpal.doctor import MIN_FREE_GB

DriveKind = Literal["fixed", "removable", "network", "other"]

_GB = 1024**3
# Return codes of GetDriveTypeW (winbase.h). Other codes map to "other".
_DRIVE_KIND_BY_CODE: dict[int, DriveKind] = {2: "removable", 3: "fixed", 4: "network"}


class DiskProbe(Protocol):
    """The disk answers the check needs. Real class: OsDiskProbe."""

    def free_bytes(self, path: Path) -> int: ...

    def can_write(self, folder: Path) -> bool: ...

    def exists(self, path: Path) -> bool: ...

    def drive_kind(self, path: Path) -> DriveKind: ...


@dataclass(frozen=True)
class LocationCheck:
    """Result of check_location. problems holds plain English, never a path."""

    free_gb: float
    enough_space: bool
    writable: bool
    is_network_or_removable: bool
    problems: tuple[str, ...]
    ok: bool


class OsDiskProbe:
    """The real disk probe. Paths that do not exist yet use their nearest existing parent."""

    def free_bytes(self, path: Path) -> int:
        return shutil.disk_usage(self._nearest_existing(path)).free

    def can_write(self, folder: Path) -> bool:
        # A real temp file is the only sure test: permissions alone can lie on Windows.
        try:
            fd, name = tempfile.mkstemp(dir=self._nearest_existing(folder), prefix="pp-write-test-")
        except OSError:
            return False
        os.close(fd)
        try:
            os.remove(name)
        except OSError:
            return False
        return True

    def exists(self, path: Path) -> bool:
        return path.exists()

    def drive_kind(self, path: Path) -> DriveKind:
        if sys.platform != "win32" or not path.anchor:
            return "other"
        code = ctypes.windll.kernel32.GetDriveTypeW(path.anchor)
        return _DRIVE_KIND_BY_CODE.get(code, "other")

    def _nearest_existing(self, path: Path) -> Path:
        for candidate in (path, *path.parents):
            if self.exists(candidate):
                return candidate
        return path


def check_location(
    path: Path,
    *,
    min_free_gb: float = MIN_FREE_GB,
    probe: DiskProbe | None = None,
) -> LocationCheck:
    disk = probe if probe is not None else OsDiskProbe()
    raw_gb = disk.free_bytes(path) / _GB
    enough_space = raw_gb >= min_free_gb
    writable = disk.can_write(path)
    kind = disk.drive_kind(path)
    free_gb = round(raw_gb, 1)
    return LocationCheck(
        free_gb=free_gb,
        enough_space=enough_space,
        writable=writable,
        is_network_or_removable=kind in ("removable", "network"),
        problems=_problems(free_gb, min_free_gb, enough_space, writable),
        ok=writable and enough_space,
    )


def _problems(
    free_gb: float, min_free_gb: float, enough_space: bool, writable: bool
) -> tuple[str, ...]:
    problems: list[str] = []
    if not enough_space:
        problems.append(f"Not enough free space: {free_gb:.1f} GB free, {min_free_gb:g} GB needed.")
    if not writable:
        problems.append("The data folder cannot be written to.")
    return tuple(problems)
