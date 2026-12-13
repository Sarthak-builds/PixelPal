"""Make a consistent, encrypted snapshot of the database (`pp backup`, ADR 0005)."""

import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pixelpal.db.connection import open_encrypted

BACKUP_DIR_NAME = "backups"
# Microseconds in the name keep it unique and keep name order equal to time order.
_NAME = re.compile(r"pixelpal-\d{8}T\d{12}Z\.db")


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _free_name(folder: Path, moment: datetime) -> Path:
    while True:
        path = folder / f"pixelpal-{moment:%Y%m%dT%H%M%S%f}Z.db"
        if not path.exists():
            return path
        moment += timedelta(microseconds=1)


def backup_database(
    db_path: Path,
    key_hex: str,
    keep: int = 3,
    now: Callable[[], datetime] = _utc_now,
) -> Path:
    """Copy the database with the SQLite backup API, then keep only the newest `keep` snapshots.

    The snapshot is a page copy, so it stays encrypted with the same key.
    """
    folder = db_path.parent / BACKUP_DIR_NAME
    target = _free_name(folder, now())
    # The copy gets a name that is not a snapshot name, so a failed copy is never pruned or listed.
    partial = target.with_name(target.name + ".part")
    try:
        _copy(db_path, partial, key_hex)
        partial.replace(target)
    except BaseException:
        _remove_partial(partial)
        raise
    _prune(folder, keep)
    return target


def _copy(db_path: Path, destination: Path, key_hex: str) -> None:
    source = open_encrypted(db_path, key_hex)
    try:
        # Made only after the key opened the database: a bad key leaves nothing behind.
        destination.parent.mkdir(parents=True, exist_ok=True)
        copy = open_encrypted(destination, key_hex)
        try:
            source.backup(copy)
        finally:
            copy.close()
    finally:
        source.close()


def _remove_partial(partial: Path) -> None:
    for suffix in ("", "-wal", "-shm", "-journal"):
        partial.with_name(partial.name + suffix).unlink(missing_ok=True)


def list_backups(db_path: Path) -> list[Path]:
    """The snapshots that exist now, oldest first. A hard forget warns about them (ADR 0013)."""
    folder = db_path.parent / BACKUP_DIR_NAME
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if _NAME.fullmatch(p.name))


def _prune(folder: Path, keep: int) -> None:
    # Only files that match the backup name are ever deleted.
    snapshots = sorted(p for p in folder.iterdir() if _NAME.fullmatch(p.name))
    for old in snapshots[: max(len(snapshots) - keep, 0)]:
        old.unlink()
