"""`pp doctor`: checks that the machine can run PixelPal. One small result per check."""

import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import sqlcipher3
import sqlite_vec

from pixelpal.config import Settings
from pixelpal.db.connection import InvalidKeyError, WrongKeyError, open_encrypted
from pixelpal.db.sql import load_sql
from pixelpal.memory.provenance import count_derived_facts, uncovered_facts
from pixelpal.security.keys import KeyStore


class MemoryConnection(Protocol):
    """The small part of a SQLite connection the checks use."""

    def execute(self, sql: str, /) -> Any: ...

    def executescript(self, sql: str, /) -> Any: ...

    def enable_load_extension(self, enabled: bool, /) -> None: ...

    def close(self) -> None: ...


MemoryFactory = Callable[[], MemoryConnection]
DiskFree = Callable[[Path], int]

# Start value: room for the database, its backups and thumbnails. Tune after real runs.
MIN_SQLITE = (3, 41, 0)
MIN_FREE_GB = 2.0
_GB = 1024**3


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str


def _memory_connection() -> sqlcipher3.Connection:
    return sqlcipher3.connect(":memory:")


def check_vec(factory: MemoryFactory) -> CheckResult:
    """sqlite-vec is a loadable extension: Python blocks loading until we switch it on."""
    conn = factory()
    try:
        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        version = conn.execute(load_sql("internal/doctor_vec_version.sql")).fetchone()[0]
    except (sqlcipher3.Error, AttributeError, OSError, ImportError) as error:
        return CheckResult("sqlite-vec", False, f"cannot load: {error}")
    finally:
        conn.close()
    return CheckResult("sqlite-vec", True, str(version))


def check_sqlite_version() -> CheckResult:
    version = sqlcipher3.sqlite_version_info
    text = ".".join(str(part) for part in version)
    return CheckResult("sqlite version", tuple(version) >= MIN_SQLITE, text)


def _fts_check(factory: MemoryFactory, name: str, create_sql: str, match_sql: str) -> CheckResult:
    """Build a throwaway virtual table in memory and search it: proves the feature works."""
    conn = factory()
    try:
        conn.executescript(load_sql(create_sql))
        hits = conn.execute(load_sql(match_sql)).fetchone()[0]
    except sqlcipher3.Error as error:
        return CheckResult(name, False, f"not available: {error}")
    finally:
        conn.close()
    return CheckResult(name, hits == 1, "works" if hits == 1 else "no match")


def check_fts5(factory: MemoryFactory) -> CheckResult:
    return _fts_check(
        factory, "fts5", "internal/doctor_fts5_create.sql", "internal/doctor_fts5_match.sql"
    )


def check_trigram(factory: MemoryFactory) -> CheckResult:
    return _fts_check(
        factory,
        "fts5 trigram",
        "internal/doctor_trigram_create.sql",
        "internal/doctor_trigram_match.sql",
    )


def check_cipher(factory: MemoryFactory) -> CheckResult:
    """SQLCipher answers `cipher_version` only when the cipher library is really linked in."""
    conn = factory()
    try:
        row = conn.execute(load_sql("internal/doctor_cipher_version.sql")).fetchone()
    except sqlcipher3.Error as error:
        return CheckResult("cipher", False, f"no answer: {error}")
    finally:
        conn.close()
    if not row or not row[0]:
        return CheckResult("cipher", False, "no cipher version")
    return CheckResult("cipher", True, str(row[0]))


def _free_bytes(folder: Path) -> int:
    return shutil.disk_usage(folder).free


def check_disk(db_path: Path, disk_free: DiskFree) -> CheckResult:
    # The database folder may not exist yet (before `pp init`): use the nearest parent.
    folder = db_path.parent
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    free_gb = disk_free(folder) / _GB
    return CheckResult("free disk", free_gb >= MIN_FREE_GB, f"{free_gb:.1f} GB")


SKIPPED = "skipped: not initialised"


def check_database(db_path: Path, key_store: KeyStore) -> list[CheckResult]:
    """Checks on the real database. No file or no key means `pp init` has not run: skip."""
    key = key_store.get_key()
    if not db_path.exists() or key is None:
        return [
            CheckResult("key opens database", True, SKIPPED),
            CheckResult("wal mode", True, SKIPPED),
        ]
    try:
        conn = open_encrypted(db_path, key)
    except (WrongKeyError, InvalidKeyError):
        return [
            CheckResult("key opens database", False, "the stored key does not open it"),
            CheckResult("wal mode", True, "skipped: database not open"),
        ]
    try:
        mode = str(conn.execute(load_sql("internal/doctor_journal_mode.sql")).fetchone()[0])
        provenance = check_provenance(conn)
    finally:
        conn.close()
    return [
        CheckResult("key opens database", True, "yes"),
        CheckResult("wal mode", mode == "wal", mode),
        provenance,
    ]


def check_provenance(conn: sqlcipher3.Connection) -> CheckResult:
    """Every derived fact must reach a photo through `lineage` (coverage target 100%)."""
    missing = len(uncovered_facts(conn))
    if missing == 0:
        return CheckResult("provenance coverage", True, "100%")
    detail = f"{missing} of {count_derived_facts(conn)} derived facts have no photo evidence"
    return CheckResult("provenance coverage", False, detail)


def check_source_folders(folders: list[Path]) -> list[CheckResult]:
    """One line per folder, by number only: a path or folder name may be private."""
    results = []
    for number, folder in enumerate(folders, start=1):
        readable = folder.is_dir() and os.access(folder, os.R_OK)
        results.append(
            CheckResult(f"source folder {number}", readable, "OK" if readable else "missing")
        )
    return results


def run_doctor(
    settings: Settings,
    key_store: KeyStore,
    memory_factory: MemoryFactory = _memory_connection,
    disk_free: DiskFree = _free_bytes,
) -> list[CheckResult]:
    return [
        check_sqlite_version(),
        check_vec(memory_factory),
        check_fts5(memory_factory),
        check_trigram(memory_factory),
        check_cipher(memory_factory),
        *check_database(settings.db_path, key_store),
        *check_source_folders(settings.source_folders),
        check_disk(settings.db_path, disk_free),
    ]


def format_report(results: list[CheckResult]) -> str:
    lines = [f"{'OK' if r.ok else 'FAIL'}  {r.name}: {r.detail}" for r in results]
    return "\n".join(lines)


def exit_code(results: list[CheckResult]) -> int:
    return 0 if all(r.ok for r in results) else 1
