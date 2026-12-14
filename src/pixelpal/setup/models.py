"""Model check for the setup wizard (spec 12, ticket 12.4).

Pure service: it looks at files and folders and never downloads anything or opens a socket.
The disk sits behind `FileProbe` so tests can use a fake. The embedder and OCR models have no
configured hash, so they only get a presence check.
"""

import hashlib
import os
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from typing import Protocol

from pixelpal.config import Settings

_MB = 1024 * 1024
# Read in chunks so a large model file never loads into memory at once.
_CHUNK = 1024 * 1024


class FileProbe(Protocol):
    def size(self, path: Path) -> int | None: ...

    def sha256(self, path: Path) -> str: ...


class OsFileProbe:
    """Real disk access. Reads files in 1 MB chunks to keep memory flat."""

    def size(self, path: Path) -> int | None:
        if not path.is_file():
            return None
        return path.stat().st_size

    def sha256(self, path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(_CHUNK), b""):
                digest.update(chunk)
        return digest.hexdigest()


@dataclass(frozen=True)
class ModelStatus:
    key: str  # stable id, for example 'face_detector'
    title: str  # plain English name
    present: bool
    verified: bool | None  # None when no hash is configured or the file is absent
    size_mb: float | None
    needed_for: str
    how_to_fix: str


_EMBEDDER_FIX = "Accept the model terms on the Hugging Face site, sign in once, then check again."
_OCR_FIX = "Install the text reader package, then check again."
_FACE_MISSING_FIX = "Put the model file back in place, then check again."
_FACE_BAD_HASH_FIX = "Get a fresh copy of the model file, because the current one is damaged."
_READY_FIX = "No action needed."


def _hf_hub_root() -> Path:
    # Read at call time so a test can point HF_HOME at a temp folder.
    home = os.environ.get("HF_HOME")
    if home:
        return Path(home) / "hub"
    return Path.home() / ".cache" / "huggingface" / "hub"


def _face_status(
    key: str,
    title: str,
    needed_for: str,
    path: Path,
    expected_sha: str,
    probe: FileProbe,
) -> ModelStatus:
    size = probe.size(path)
    if size is None:
        return ModelStatus(key, title, False, None, None, needed_for, _FACE_MISSING_FIX)
    verified: bool | None = None
    if expected_sha:
        verified = probe.sha256(path) == expected_sha.lower()
    fix = _READY_FIX
    if verified is False:
        fix = _FACE_BAD_HASH_FIX
    return ModelStatus(key, title, True, verified, size / _MB, needed_for, fix)


def _embedder_status(model_id: str) -> ModelStatus:
    folder = _hf_hub_root() / ("models--" + model_id.replace("/", "--"))
    present = folder.is_dir()
    fix = _READY_FIX if present else _EMBEDDER_FIX
    return ModelStatus(
        "embedder",
        "Search model",
        present,
        None,
        None,
        "Lets you search photos by words and by picture.",
        fix,
    )


def _ocr_status() -> ModelStatus:
    # find_spec locates the package without importing it, so the check stays cheap.
    present = find_spec("rapidocr") is not None
    fix = _READY_FIX if present else _OCR_FIX
    return ModelStatus(
        "ocr",
        "Text reader",
        present,
        None,
        None,
        "Reads printed text in photos.",
        fix,
    )


def check_models(settings: Settings, *, fs: FileProbe | None = None) -> list[ModelStatus]:
    probe: FileProbe = fs if fs is not None else OsFileProbe()
    return [
        _face_status(
            "face_detector",
            "Face detector",
            "Finds faces in photos.",
            settings.faces_yunet_path,
            settings.faces_yunet_sha256,
            probe,
        ),
        _face_status(
            "face_recogniser",
            "Face recogniser",
            "Tells which faces belong to the same person.",
            settings.faces_sface_path,
            settings.faces_sface_sha256,
            probe,
        ),
        _embedder_status(settings.embedder_model_id),
        _ocr_status(),
    ]


def all_ready(statuses: list[ModelStatus]) -> bool:
    return all(status.present and status.verified is not False for status in statuses)
