import json
from pathlib import Path

import pytest
import sqlcipher3
from conftest import FakeKeyStore

from pixelpal.config import Settings
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.doctor import CheckResult, exit_code, format_report, run_doctor


def five_gb_free(folder: Path) -> int:
    # A fake, so these tests do not depend on the real free space of the machine.
    return 5 * 1024**3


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


class MissingExtensionConnection(NoExtensionConnection):
    """A connection whose extension file cannot be loaded (OSError, not a SQLite error)."""

    def enable_load_extension(self, enabled: bool) -> None:
        raise OSError("vec0.dll not found")


def test_doctor_reports_failure_when_extension_file_is_missing(key_store: FakeKeyStore) -> None:
    results = run_doctor(Settings(), key_store, memory_factory=MissingExtensionConnection)

    vec = next(r for r in results if r.name == "sqlite-vec")
    assert not vec.ok
    assert "vec0.dll" in vec.detail


def test_doctor_reports_failure_when_extension_loading_off(key_store: FakeKeyStore) -> None:
    results = run_doctor(Settings(), key_store, memory_factory=NoExtensionConnection)

    report = format_report(results)
    assert "FAIL" in report
    assert "sqlite-vec" in report
    assert exit_code(results) == 1


def test_doctor_reports_cipher_version_when_cipher_is_linked(key_store: FakeKeyStore) -> None:
    lines = format_report(run_doctor(Settings(), key_store, disk_free=five_gb_free)).splitlines()

    cipher = next(line for line in lines if "cipher" in line)
    assert cipher.startswith("OK") and any(ch.isdigit() for ch in cipher)


def test_doctor_reports_free_disk_when_disk_has_five_gb(key_store: FakeKeyStore) -> None:
    five_gb = 5 * 1024**3

    results = run_doctor(Settings(), key_store, disk_free=lambda folder: five_gb)

    lines = format_report(results).splitlines()
    disk = next(line for line in lines if "free disk" in line)
    assert disk == "OK  free disk: 5.0 GB"


def test_doctor_skips_database_checks_when_not_initialised(key_store: FakeKeyStore) -> None:
    results = run_doctor(Settings(), key_store, disk_free=five_gb_free)

    wal = next(r for r in results if r.name == "wal mode")
    assert wal.detail == "skipped: not initialised"
    assert exit_code(results) == 0


def test_doctor_reports_fts5_and_trigram_when_sqlite_supports_them(
    key_store: FakeKeyStore,
) -> None:
    lines = format_report(run_doctor(Settings(), key_store, disk_free=five_gb_free)).splitlines()

    assert any(line.startswith("OK") and "fts5" in line for line in lines)
    assert any(line.startswith("OK") and "trigram" in line for line in lines)
    assert any(line.startswith("OK") and "sqlite version" in line for line in lines)


def _results_with_one_missing_folder(
    key_store: FakeKeyStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> list[CheckResult]:
    good = tmp_path / "secret-holiday-photos"
    good.mkdir()
    missing = tmp_path / "private-gone-folder"
    monkeypatch.setenv("PP_SOURCE_FOLDERS", json.dumps([str(good), str(missing)]))
    return run_doctor(Settings(), key_store, disk_free=five_gb_free)


def test_doctor_numbers_source_folders_when_one_is_missing(
    key_store: FakeKeyStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    results = _results_with_one_missing_folder(key_store, tmp_path, monkeypatch)

    report = format_report(results)
    assert "source folder 1: OK" in report
    assert "source folder 2: missing" in report
    assert exit_code(results) == 1


def test_doctor_prints_no_folder_path_when_one_is_missing(
    key_store: FakeKeyStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = format_report(_results_with_one_missing_folder(key_store, tmp_path, monkeypatch))

    assert "secret-holiday" not in report and "private-gone" not in report


def _initialised_results(
    key_store: FakeKeyStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> list[CheckResult]:
    db_path = tmp_path / "pixelpal.db"
    monkeypatch.setenv("PP_DB_PATH", str(db_path))
    init_database(db_path, SQL_DIR / "schema", key_store)
    return run_doctor(Settings(), key_store, disk_free=five_gb_free)


def test_doctor_never_prints_the_key_when_database_is_initialised(
    key_store: FakeKeyStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    results = _initialised_results(key_store, tmp_path, monkeypatch)

    assert key_store.key is not None and key_store.key not in format_report(results)


def test_doctor_prints_no_database_path_when_database_is_initialised(
    key_store: FakeKeyStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    results = _initialised_results(key_store, tmp_path, monkeypatch)

    assert str(tmp_path) not in format_report(results)


def test_doctor_reports_wal_and_passes_when_database_is_initialised(
    key_store: FakeKeyStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    results = _initialised_results(key_store, tmp_path, monkeypatch)

    assert next(r for r in results if r.name == "wal mode").detail == "wal"
    assert exit_code(results) == 0


def test_doctor_fails_when_a_fact_has_no_photo_evidence_in_the_database(
    key_store: FakeKeyStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pixelpal.db.connection import open_encrypted

    _initialised_results(key_store, tmp_path, monkeypatch)  # makes the database
    conn = open_encrypted(tmp_path / "pixelpal.db", str(key_store.key))
    conn.execute(
        "insert into facts (fact_key, subject, predicate, object, valid_from, recorded_at,"
        " support_count, confidence, trust_tier) values ('k', 'person:1', 'visits', 'place:1',"
        " '2026-12-13T12:00:00Z', '2026-12-13T12:00:00Z', 2, 0.9, 'deterministic')"
    )
    conn.commit()
    conn.close()

    results = run_doctor(Settings(), key_store, disk_free=five_gb_free)

    assert next(r for r in results if r.name == "provenance coverage").ok is False
    assert exit_code(results) == 1
