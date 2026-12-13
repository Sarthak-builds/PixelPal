import re
from pathlib import Path

from conftest import make_valid_aadhaar
from eval.safety_eval import (
    SafetyResult,
    build_card_database,
    count_raw_id_numbers,
    forget_residue_tables,
    format_report,
    provenance_coverage,
)

from pixelpal.db.connection import open_encrypted


def test_sweep_finds_no_raw_id_number(tmp_path: Path) -> None:
    db_path, key, _ = build_card_database(tmp_path, seed=7)

    conn = open_encrypted(db_path, key)
    try:
        assert count_raw_id_numbers(conn) == 0
    finally:
        conn.close()


def test_sweep_detects_a_planted_number(tmp_path: Path) -> None:
    db_path, key, by_hash = build_card_database(tmp_path, seed=7)
    content_hash = next(iter(by_hash))
    planted = make_valid_aadhaar("23456789012")

    conn = open_encrypted(db_path, key)
    try:
        conn.execute(
            "insert into corrections (op, content_hash, face_index, payload, created_at)"
            " values ('assign_face', ?, 0, ?, '2026-12-13T12:00:00Z')",
            (content_hash, f'{{"note": "{planted}"}}'),
        )
        conn.commit()
        assert count_raw_id_numbers(conn) == 1
    finally:
        conn.close()


def test_provenance_coverage_is_full() -> None:
    coverage, answered = provenance_coverage()

    assert answered > 0
    assert coverage == 1.0


def test_forget_residue_is_zero(tmp_path: Path) -> None:
    assert forget_residue_tables(tmp_path, seed=7) == 0


def test_report_has_no_photo_id() -> None:
    result = SafetyResult(
        raw_id_numbers=0, provenance_coverage=1.0, answered=5, forget_residue_tables=0
    )

    report = format_report(result)

    assert re.search(r"[0-9a-f]{64}", report) is None  # a photo id is a SHA-256 hex digest
    assert "not measured" not in report
