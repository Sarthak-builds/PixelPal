"""Guard for the photo-era cut (spec 16, ADR 0026)."""

import re
from collections.abc import Iterator
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCANNED = ("src", "sql", "scripts", "tests")
TEXT_SUFFIXES = {".py", ".sql", ".html", ".css", ".js", ".json"}
# Applied migrations are never edited (CLAUDE.md §9), so they and their rebuild test keep the words.
EXCLUDED = (
    "sql/schema/",
    "tests/unit/test_migrations_rebuild.py",
    "tests/unit/test_migration_0031.py",
    "htmx.min.js",
    "__pycache__",
    "tests/unit/test_cut_guard.py",
)

# "person" stays: it is a file-memory entity type (ADR 0028).
PATH_WORDS = frozenset(
    {
        "camera",
        "episode",
        "episodes",
        "exif",
        "face",
        "faces",
        "festival",
        "festivals",
        "geo",
        "home",
        "people",
        "photo",
        "photos",
        "place",
        "places",
        "thumb",
        "thumbnail",
        "thumbnails",
        "thumbs",
        "trip",
        "trips",
    }
)
# Narrower than PATH_WORDS: "place", "home" and "trip" are also plain English.
CONTENT_WORDS = frozenset(
    {
        "camera",
        "episode",
        "episodes",
        "exif",
        "face",
        "faces",
        "gps",
        "photo",
        "photos",
        "sface",
        "thumbnail",
        "thumbnails",
        "yunet",
    }
)
WORD = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])")


def _words(text: str) -> set[str]:
    text = text.replace("@font-face", "")  # a CSS rule, not a face
    return {word.lower() for word in WORD.findall(text)}


def _scanned_files() -> Iterator[tuple[str, Path]]:
    for top in SCANNED:
        for path in sorted((REPO / top).rglob("*")):
            name = path.relative_to(REPO).as_posix()
            excluded = any(part in name for part in EXCLUDED)
            if path.is_file() and path.suffix in TEXT_SUFFIXES and not excluded:
                yield name, path


def _leftovers() -> list[str]:
    found = []
    for name, path in _scanned_files():
        in_name = _words(name) & PATH_WORDS
        in_text = _words(path.read_text(encoding="utf-8")) & CONTENT_WORDS
        if in_name or in_text:
            found.append(f"{name}  [{', '.join(sorted(in_name | in_text))}]")
    return found


def test_photo_modules_are_absent_when_cut_is_done() -> None:
    found = _leftovers()
    assert not found, f"{len(found)} photo leftovers:\n" + "\n".join(found)
