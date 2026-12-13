"""Photo identity: the SHA-256 of the file bytes (ADR 0006)."""

import hashlib
from pathlib import Path

_CHUNK = 1024 * 1024


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:  # read-only: the scanner never writes to a source folder
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()
