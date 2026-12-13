"""Scan source folders: record photos and files, and enqueue jobs. Read-only on the folders."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.db.tombstones import has_tombstones, is_forgotten
from pixelpal.db.writer import Writer
from pixelpal.ingest.hashing import sha256_file
from pixelpal.ingest.jobs import (
    DOCS_MODEL_ID,
    EMBED_MODEL_ID,
    EXIF_MODEL_ID,
    FACES_MODEL_ID,
    OCR_MODEL_ID,
    PLACES_MODEL_ID,
    STAGE_DOCS,
    STAGE_EMBED_IMG,
    STAGE_EXIF,
    STAGE_FACES,
    STAGE_OCR,
    STAGE_PLACES,
    STAGE_THUMB,
    THUMB_MODEL_ID,
    enqueue,
)
from pixelpal.times import utc_text

# ADR 0010: JPEG, HEIC, PNG and WebP.
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".heic", ".png", ".webp"}
# Stage order: exif, thumb, embed_img, faces, ocr, docs, embed_txt. `embed_txt` is queued by the
# OCR stage, when text was stored. `docs` waits as pending until the photo has stored text.
PHOTO_STAGES = (
    (STAGE_EXIF, EXIF_MODEL_ID),
    (STAGE_THUMB, THUMB_MODEL_ID),
    (STAGE_EMBED_IMG, EMBED_MODEL_ID),
    (STAGE_FACES, FACES_MODEL_ID),
    (STAGE_OCR, OCR_MODEL_ID),
    (STAGE_DOCS, DOCS_MODEL_ID),
    (STAGE_PLACES, PLACES_MODEL_ID),
)
MIN_AGE = timedelta(seconds=8)  # start value (ADR 0010)


@dataclass
class ScanReport:
    new_photos: int = 0
    jobs_created: int = 0
    moved: int = 0
    missing: int = 0
    waiting: int = 0
    unreadable: int = 0
    edited: int = 0
    forgotten: int = 0
    folders_not_found: int = 0


@dataclass(frozen=True)
class SeenFile:
    path: Path
    size_bytes: int
    mtime_ns: int
    content_hash: str


def scan_folders(
    folders: Sequence[Path],
    writer: Writer,
    now: datetime,
    hash_file: Callable[[Path], str] = sha256_file,
    hmac_key: Callable[[], bytes] | None = None,
) -> ScanReport:
    here = [folder for folder in folders if folder.is_dir()]
    report = ScanReport(folders_not_found=len(folders) - len(here))
    on_disk = [
        path
        for folder in here
        for path in sorted(folder.rglob("*"))
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
    ]
    seen: list[SeenFile] = []
    for path in on_disk:
        try:
            if _is_stable(path, now):
                seen.append(_look_at(path, hash_file))
            else:
                report.waiting += 1
        except OSError:
            # Locked, no permission, or deleted after the listing. Skip it and go on. Never
            # show the error text: it holds the path, and paths are private (ADR 0010).
            report.unreadable += 1
    on_disk_paths = {str(path) for path in on_disk}  # an unreadable file is still on disk
    return writer.submit(
        lambda conn: _apply(conn, seen, on_disk_paths, here, now, report, hmac_key)
    ).result()


def _apply(
    conn: sqlcipher3.Connection,
    seen: list[SeenFile],
    on_disk_paths: set[str],
    here: list[Path],
    now: datetime,
    report: ScanReport,
    hmac_key: Callable[[], bytes] | None,
) -> ScanReport:
    stamp = utc_text(now)
    if hmac_key is not None and has_tombstones(conn):
        # A hard forget leaves a tombstone: the same bytes stay out. The key is read only now,
        # so a scan with nothing forgotten never asks the keyring.
        key = hmac_key()
        kept = [i for i in seen if not is_forgotten(conn, "photo", i.content_hash, key)]
        report.forgotten += len(seen) - len(kept)
        seen = kept
    known = {
        row[0]: (row[1], row[2]) for row in conn.execute(load_sql("internal/select_files.sql"))
    }
    new_hashes = {item.content_hash for item in seen if str(item.path) not in known}
    for item in seen:
        before = known.get(str(item.path))
        if before is not None and before[0] != item.content_hash:
            # Same path, new bytes: a new photo. The old photo stays until the owner forgets it.
            report.edited += 1
        added = conn.execute(load_sql("internal/insert_photo.sql"), (item.content_hash, stamp))
        report.new_photos += added.rowcount
        conn.execute(
            load_sql("internal/upsert_file.sql"),
            (str(item.path), item.content_hash, item.size_bytes, item.mtime_ns, stamp, stamp),
        )
        for stage, model_id in PHOTO_STAGES:
            if enqueue(conn, item.content_hash, stage, model_id, now):
                report.jobs_created += 1
    for path, (content_hash, status) in known.items():
        # Rows outside the scanned folders say nothing about this scan.
        if path in on_disk_paths or status != "present" or not _is_under(path, here):
            continue
        if content_hash in new_hashes:
            # The same bytes now live at a new path: the file moved, it is not a new photo.
            conn.execute(load_sql("internal/delete_file.sql"), (path,))
            report.moved += 1
        else:
            conn.execute(load_sql("internal/mark_file_missing.sql"), (path,))
            report.missing += 1
    return report


def _is_under(path: str, folders: list[Path]) -> bool:
    return any(Path(path).is_relative_to(folder) for folder in folders)


def _is_stable(path: Path, now: datetime) -> bool:
    """A file written in the last 8 seconds may still be changing (ADR 0010)."""
    modified = datetime.fromtimestamp(path.stat().st_mtime, UTC)
    return now - modified >= MIN_AGE


def _look_at(path: Path, hash_file: Callable[[Path], str]) -> SeenFile:
    stat = path.stat()
    return SeenFile(path, stat.st_size, stat.st_mtime_ns, hash_file(path))
