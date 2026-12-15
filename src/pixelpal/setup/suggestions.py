"""Folders the wizard offers as one click (spec 12).

Windows can move the Pictures folder (OneDrive does), so the real place comes from the registry
shell folders, not from `~/Pictures`. The page never takes a path from a request: it takes an
index into this list.
"""

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

SUB_FOLDERS = (
    ("Screenshots", "Screenshots"),
    ("Camera Roll", "Camera Roll"),
    ("Saved Pictures", "Saved Pictures"),
)
_SHELL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"


@dataclass(frozen=True)
class Suggestion:
    title: str
    path: Path


def pictures_folder() -> Path:
    """The Pictures folder the person really uses (it may live inside OneDrive)."""
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _SHELL_KEY) as key:
                value, _ = winreg.QueryValueEx(key, "My Pictures")
            return Path(os.path.expandvars(str(value)))
        except OSError:
            pass
    return Path.home() / "Pictures"


def suggest_folders(
    pictures: Path, *, is_dir: Callable[[Path], bool] = Path.is_dir
) -> list[Suggestion]:
    """Pictures and its usual photo sub folders, only those that exist."""
    candidates = [Suggestion("Pictures", pictures)]
    candidates += [Suggestion(title, pictures / name) for title, name in SUB_FOLDERS]
    return [item for item in candidates if is_dir(item.path)]


def default_suggestions() -> list[Suggestion]:
    return suggest_folders(pictures_folder())


def is_cloud_synced(path: Path) -> bool:
    """A folder inside OneDrive: photos kept only online are downloaded when they are read."""
    return any(part.lower().startswith("onedrive") for part in path.parts)
