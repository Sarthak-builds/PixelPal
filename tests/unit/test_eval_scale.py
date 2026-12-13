import numpy as np
import pytest
import sqlcipher3
from eval.scale import ScaleResult, build_injected_db, format_report, measure_latency


@pytest.fixture
def injected() -> sqlcipher3.Connection:
    conn = build_injected_db(200, seed=1)
    yield conn
    conn.close()


def test_injected_gallery_has_requested_size(injected: sqlcipher3.Connection) -> None:
    photos = injected.execute("select count(*) from photos").fetchone()[0]
    vectors = injected.execute("select count(*) from vec_img_eg2_768").fetchone()[0]

    assert photos == 200
    assert vectors == 200


def test_vectors_are_unit_length_when_injected(injected: sqlcipher3.Connection) -> None:
    rows = injected.execute("select embedding from vec_img_eg2_768").fetchall()
    norms = [float(np.linalg.norm(np.frombuffer(row[0], dtype=np.float32))) for row in rows]

    assert np.allclose(norms, 1.0, atol=1e-4)


def test_latency_report_has_p95_for_query_and_vector(injected: sqlcipher3.Connection) -> None:
    result = measure_latency(injected, queries=5, seed=1)

    assert result.query_p95_ms >= result.query_p50_ms >= 0
    assert result.vector_p95_ms >= result.vector_p50_ms >= 0
    assert "p95" in format_report([result])


def test_report_marks_sizes_not_run_as_not_measured() -> None:
    result = ScaleResult(10_000, 1.0, 2.0, 0.5, 0.6, 5)

    report = format_report([result])

    missing_row = next(ln for ln in report.splitlines() if "| 100000 |" in ln)
    run_row = next(ln for ln in report.splitlines() if "| 10000 |" in ln)
    assert "not measured" in missing_row
    assert "not measured" not in run_row


def test_same_seed_gives_same_vectors() -> None:
    first = build_injected_db(200, seed=7)
    second = build_injected_db(200, seed=7)
    try:
        query = "select embedding from vec_img_eg2_768 order by content_hash"
        assert first.execute(query).fetchall() == second.execute(query).fetchall()
    finally:
        first.close()
        second.close()
