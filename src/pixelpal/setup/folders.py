"""Rules for the list of photo folders. One place for the wizard and the app (spec 12).

Pure functions. The pages call them; they never touch the disk list or the config file.
"""

import os
from pathlib import Path

CANCELLED = "No folder chosen"
DUPLICATE = "That folder is already in the list."
NESTED = "That folder is inside a folder in the list, or contains one. Choose another."
BAD_INDEX = "That folder is not in the list."
CLOUD_NOTE = (
    "Added. This folder is synced with OneDrive. Photos kept only online are downloaded "
    "when PixelPal reads them."
)


def folder_key(path: Path) -> Path:
    """Comparison form: absolute and case-folded on Windows, so one folder has one key."""
    return Path(os.path.normcase(str(path.resolve())))


def is_duplicate(new: Path, existing: list[Path]) -> bool:
    return any(folder_key(new) == folder_key(old) for old in existing)


def is_nested(new: Path, existing: list[Path]) -> bool:
    """True when `new` is inside an existing folder, or an existing folder is inside `new`."""
    new_key = folder_key(new)
    return any(
        folder_key(old) in new_key.parents or new_key in folder_key(old).parents for old in existing
    )


def parse_index(raw: str | None) -> int:
    """The list position a form sent. -1 when it is not a number."""
    try:
        return int(raw or "")
    except ValueError:
        return -1
