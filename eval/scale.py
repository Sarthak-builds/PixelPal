"""Scale and latency eval on injected synthetic galleries (ADR 0016; spec 09, ticket 9.8).

Rows go straight into the tables with executemany: no image is decoded and no model runs. The
vectors are random unit vectors, so the numbers show the cost of the index and the pipeline at
a given size, not retrieval quality. The targets are for 100 000 photos. Sizes that were not run
say `not measured`.

Run: uv run python -m eval.scale --sizes 10000 50000 100000 --seed 1 --out <file>
"""

import argparse
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import sqlcipher3
import sqlite_vec
import typer
from numpy.typing import NDArray
from tests.golden.queries import QUERIES

from pixelpal.config import Settings
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.query.find_photos import SearchFilters, _knn_ranking
from pixelpal.query.pipeline import PipelineDeps, ask

DIM = 768
BATCH = 2_000
STANDARD_SIZES = (10_000, 50_000, 100_000)
TARGET_PHOTOS = 100_000
QUERY_P95_TARGET_MS = 500.0  # architecture.md section 15
VECTOR_P95_TARGET_MS = 150.0  # tests/unit/test_knn_latency.py budget
WORDS = ("kayak", "beach", "goa", "cafe", "invoice", "park", "diwali", "wedding", "mall", "hotel")
GOLDEN_SAMPLE = QUERIES[::20]  # five queries spread over the intents
IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=IST)


@dataclass(frozen=True)
class ScaleResult:
    photos: int
    query_p50_ms: float
    query_p95_ms: float
    vector_p50_ms: float
    vector_p95_ms: float
    queries: int


def _empty_database() -> sqlcipher3.Connection:
    conn = sqlcipher3.connect(":memory:")
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    migrate(conn, SQL_DIR / "schema")
    return conn


def _unit_vectors(rng: np.random.Generator, count: int) -> NDArray[np.float32]:
    raw = rng.normal(size=(count, DIM)).astype(np.float32)
    return raw / np.linalg.norm(raw, axis=1, keepdims=True)


def _insert_batch(
    conn: sqlcipher3.Connection, rng: np.random.Generator, start: int, count: int
) -> None:
    vectors = _unit_vectors(rng, count)
    years = rng.integers(2015, 2026, size=count)
    words = rng.choice(WORDS, size=(count, 3))
    stamp = "2026-01-01T00:00:00Z"
    hashes = [f"{start + i:064x}" for i in range(count)]
    conn.executemany(
        "insert into photos (content_hash, taken_at_utc, recorded_at) values (?, ?, ?)",
        [(h, f"{int(years[i])}-06-01T10:00:00Z", stamp) for i, h in enumerate(hashes)],
    )
    conn.executemany(
        "insert into vec_img_eg2_768 (content_hash, taken_year, embedding) values (?, ?, ?)",
        [(h, int(years[i]), vectors[i].tobytes()) for i, h in enumerate(hashes)],
    )
    conn.executemany(
        "insert into photo_text (content_hash, text_masked, language, engine, model_id,"
        " recorded_at) values (?, ?, 'en', 'injected', 'none', ?)",
        [(h, " ".join(str(w) for w in words[i]), stamp) for i, h in enumerate(hashes)],
    )


def build_injected_db(photos: int, seed: int) -> sqlcipher3.Connection:
    """An in-memory database with `photos` synthetic photos. The same seed gives the same rows."""
    conn = _empty_database()
    rng = np.random.default_rng(seed)
    for start in range(0, photos, BATCH):
        _insert_batch(conn, rng, start, min(BATCH, photos - start))
        conn.commit()
    return conn


def _p95_and_p50(values: list[float]) -> tuple[float, float]:
    return float(np.percentile(values, 50)), float(np.percentile(values, 95))


def _time_vector_queries(conn: sqlcipher3.Connection, queries: int, seed: int) -> list[float]:
    candidates = {row[0] for row in conn.execute("select content_hash from photos")}
    query_vectors = _unit_vectors(np.random.default_rng([seed, 1]), queries)
    depth = Settings().search_depth
    timings: list[float] = []
    for vector in query_vectors:
        start = time.perf_counter()
        _knn_ranking(conn, "img", vector, SearchFilters(), candidates, depth)
        timings.append((time.perf_counter() - start) * 1000)
    return timings


def _time_asks(conn: sqlcipher3.Connection, queries: int) -> list[float]:
    deps = PipelineDeps(FakeEmbedder(), Settings(), b"k" * 32, IST)
    ask(conn, deps, "warm up", now=NOW, new=True)  # the first call loads the intent centroids
    timings: list[float] = []
    for i in range(queries):
        text = GOLDEN_SAMPLE[i % len(GOLDEN_SAMPLE)]
        start = time.perf_counter()
        ask(conn, deps, text, now=NOW, new=True)
        timings.append((time.perf_counter() - start) * 1000)
    return timings


def measure_latency(conn: sqlcipher3.Connection, queries: int, seed: int) -> ScaleResult:
    """Time the vector KNN and the whole query pipeline, `queries` times each, warm."""
    photos = int(conn.execute("select count(*) from photos").fetchone()[0])
    vector_p50, vector_p95 = _p95_and_p50(_time_vector_queries(conn, queries, seed))
    query_p50, query_p95 = _p95_and_p50(_time_asks(conn, queries))
    return ScaleResult(photos, query_p50, query_p95, vector_p50, vector_p95, queries)


def run_scale(sizes: Sequence[int], seed: int, queries: int = 50) -> list[ScaleResult]:
    results: list[ScaleResult] = []
    for size in sizes:
        conn = build_injected_db(size, seed)
        try:
            results.append(measure_latency(conn, queries, seed))
        finally:
            conn.close()
    return results


def _verdict(result: ScaleResult) -> str:
    # The targets are set for 100k rows; a smaller run is a check, not a verdict.
    if result.photos < TARGET_PHOTOS:
        return "n/a (target is for 100k)"
    passed = (
        result.query_p95_ms < QUERY_P95_TARGET_MS and result.vector_p95_ms < VECTOR_P95_TARGET_MS
    )
    return "Pass" if passed else "Fail"


def _row(result: ScaleResult) -> str:
    return (
        f"| {result.photos} | {result.query_p50_ms:.1f} | {result.query_p95_ms:.1f} | "
        f"{result.vector_p50_ms:.2f} | {result.vector_p95_ms:.2f} | {_verdict(result)} |"
    )


def format_report(results: Sequence[ScaleResult]) -> str:
    by_size = {r.photos: r for r in results}
    rows = []
    for size in sorted({*STANDARD_SIZES, *by_size}):
        if size in by_size:
            rows.append(_row(by_size[size]))
        else:
            rows.append(f"| {size} |" + " not measured |" * 5)
    return "\n".join(
        [
            "# Phase 09 scale and latency eval (injected synthetic galleries)",
            "",
            "- data: random unit vectors and masked words, inserted with SQL; no image, no model.",
            f"- targets at {TARGET_PHOTOS} photos: query p95 < {QUERY_P95_TARGET_MS:.0f} ms "
            f"(pipeline, fake embedder); vector p95 < {VECTOR_P95_TARGET_MS:.0f} ms (KNN).",
            "",
            "| Photos | Query p50 ms | Query p95 ms | Vector p50 ms | Vector p95 ms | Pass/Fail |",
            "|---|---|---|---|---|---|",
            *rows,
            "",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", type=int, nargs="+", default=list(STANDARD_SIZES))
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    text = format_report(run_scale(args.sizes, args.seed))
    if args.out is None:
        typer.echo(text)
    else:
        args.out.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
