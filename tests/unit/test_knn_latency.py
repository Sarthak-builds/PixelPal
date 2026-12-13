import time
from pathlib import Path

import numpy as np
import pytest

from pixelpal.db.connection import open_encrypted
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR, load_sql

KEY = "ab" * 32
P95_BUDGET_MS = 150
# Result: not measured. The owner runs this test; the value goes to docs/eval-reports/.


@pytest.mark.integration
def test_knn_p95_under_budget_when_100k_vectors_and_year_filter(tmp_path: Path) -> None:
    conn = open_encrypted(tmp_path / "knn.db", KEY)
    migrate(conn, SQL_DIR / "schema")
    rng = np.random.default_rng(0)
    vectors = rng.normal(size=(100_000, 768)).astype(np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    years = rng.integers(2015, 2026, size=len(vectors))
    conn.executemany(
        "insert into vec_img_eg2_768 (content_hash, taken_year, embedding) values (?, ?, ?)",
        ((f"h{i}", int(years[i]), vectors[i].tobytes()) for i in range(len(vectors))),
    )
    sql = load_sql("queries/find_photos_rrf_knn_img.sql")
    queries = rng.normal(size=(100, 768)).astype(np.float32)
    queries /= np.linalg.norm(queries, axis=1, keepdims=True)

    timings = []
    for query in queries:
        params = {"query": query.tobytes(), "depth": 100, "year_min": 2020, "year_max": 2020}
        start = time.perf_counter()
        conn.execute(sql, params).fetchall()
        timings.append((time.perf_counter() - start) * 1000)

    assert float(np.percentile(timings, 95)) < P95_BUDGET_MS
