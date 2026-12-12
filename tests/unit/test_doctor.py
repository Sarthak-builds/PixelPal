import json
from pathlib import Path

import pytest
import sqlcipher3
from conftest import FakeKeyStore

from pixelpal.config import Settings
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.doctor import exit_code, format_report, run_doctor


class NoExtensionConnection:
    """A connection that refuses extension loading, as a locked-down SQLite build does."""

    def __init__(self) -> None:
        self._real = sqlcipher3.connect(":memory:")

    def execute(self, sql: str) -> sqlcipher3.Cursor:
        return self._real.execute(sql)

    def executescript(self, sql: str) -> sqlcipher3.Cursor:
        return self._real.executescript(sql)

    def enable_load_extension(self, enabled: bool) -> None:
        raise sqlcipher3.OperationalError("extension loading is off")

    def close(self) -> None:
        self._real.close()


def test_doctor_reports_failure_when_extension_loading_off(key_store: FakeKeyStore) -> None:
    results = run_doctor(Settings(), key_store, memory_factory=NoExtensionConnection)  # type: ignore[arg-type,return-value]

    report = format_report(results)
    assert "FAIL" in report
    assert "sqlite-vec" in report
    assert exit_code(results) == 1


def test_doctor_reports_cipher_status_and_free_disk(key_store: FakeKeyStore) -> None:
    five_gb = 5 * 1024**3

    results = run_doctor(Settings(), key_store, disk_free=lambda folder: five_gb)

    lines = format_report(results).splitlines()
    cipher = next(line for line in lines if "cipher" in line)
    disk = next(line for line in lines if "free disk" in line)
    assert cipher.startswith("OK") and any(ch.isdigit() for ch in cipher)
    assert disk == "OK  free disk: 5.0 GB"


def test_doctor_skips_database_checks_when_not_initialised(key_store: FakeKeyStore) -> None:
    results = run_doctor(Settings(), key_store)

    wal = next(r for r in results if r.name == "wal mode")
    assert wal.detail == "skipped: not initialised"
    assert exit_code(results) == 0


def test_doctor_reports_fts5_and_trigram_when_sqlite_supports_them(
    key_store: FakeKeyStore,
) -> None:
    lines = format_report(run_doctor(Settings(), key_store)).splitlines()

    assert any(line.startswith("OK") and "fts5" in line for line in lines)
    assert any(line.startswith("OK") and "trigram" in line for line in lines)
    assert any(line.startswith("OK") and "sqlite version" in line for line in lines)


def test_doctor_counts_source_folders_without_printing_paths_when_one_is_missing(
    key_store: FakeKeyStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    good = tmp_path / "secret-holiday-photos"
    good.mkdir()
    missing = tmp_path / "private-gone-folder"
    monkeypatch.setenv("PP_SOURCE_FOLDERS", json.dumps([str(good), str(missing)]))

    results = run_doctor(Settings(), key_store)

    report = format_report(results)
    assert "source folder 1: OK" in report
    assert "source folder 2: missing" in report
    assert "secret-holiday" not in report and "private-gone" not in report
    assert exit_code(results) == 1


def test_doctor_never_prints_the_key_when_database_is_initialised(
    key_store: FakeKeyStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "pixelpal.db"
    monkeypatch.setenv("PP_DB_PATH", str(db_path))
    init_database(db_path, SQL_DIR / "schema", key_store)

    results = run_doctor(Settings(), key_store)

    assert key_store.key is not None and key_store.key not in format_report(results)
    assert next(r for r in results if r.name == "wal mode").detail == "wal"
    assert str(tmp_path) not in format_report(results)
    assert exit_code(results) == 0
