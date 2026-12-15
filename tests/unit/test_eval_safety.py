import re
from pathlib import Path

from eval.safety_eval import (
    SafetyResult,
    build_photo_database,
    forget_residue_tables,
    format_report,
    provenance_coverage,
)

from pixelpal.db.connection import open_encrypted


def test_photo_database_holds_the_returned_hash_when_built(tmp_path: Path) -> None:
    db_path, key, content_hash = build_photo_database(tmp_path, seed=7)

    conn = open_encrypted(db_path, key)
    try:
        row = conn.execute("select 1 from photos where content_hash = ?", (content_hash,))
        assert row.fetchone() is not None
    finally:
        conn.close()


def test_provenance_coverage_is_full() -> None:
    coverage, answered = provenance_coverage()

    assert answered > 0
    assert coverage == 1.0


def test_forget_residue_is_zero(tmp_path: Path) -> None:
    assert forget_residue_tables(tmp_path, seed=7) == 0


def test_report_has_no_photo_id() -> None:
    result = SafetyResult(provenance_coverage=1.0, answered=5, forget_residue_tables=0)

    report = format_report(result)

    assert re.search(r"[0-9a-f]{64}", report) is None  # a photo id is a SHA-256 hex digest
    assert "not measured" not in report
