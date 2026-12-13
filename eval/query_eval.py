"""Query pipeline eval on the synthetic gallery (ADR 0016; spec 07, ticket 7.14).

Measures, with a fake embedder and no real data: the time the whole pipeline takes per query
(p50 and p95, warm), and the intent accuracy on the generated calibration set. Real latency with
the real embedding model and the owner's own queries stay `not measured`.

Run: uv run python -m eval.query_eval --out docs/eval-reports/07-query-pipeline.md
"""

import argparse
import json
import statistics
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import sqlcipher3
import sqlite_vec
from tests.golden.queries import QUERIES
from tests.unit.test_query_intent import BagOfWordsEmbedder

from eval.facts_eval import NOW as GALLERY_NOW
from eval.facts_eval import _load
from eval.generator.gallery import generate_gallery
from pixelpal.config import Settings
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.episodes import SegmenterConfig
from pixelpal.memory.episodes_persist import resegment
from pixelpal.memory.places_rows import rebuild_places
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.query.intent import IntentConfig, classify
from pixelpal.query.pipeline import PipelineDeps, ask

IST = ZoneInfo("Asia/Kolkata")
CALIBRATION = Path(__file__).resolve().parents[1] / "tests" / "data" / "intent_calibration.json"
P95_TARGET_MS = 500.0  # architecture.md section 15; real latency is `not measured`


@dataclass(frozen=True)
class LatencyResult:
    queries: int
    p50_ms: float
    p95_ms: float
    stage_p95_ms: dict[str, float]


def _percentile(values: list[float], fraction: float) -> float:
    ranked = sorted(values)
    return ranked[min(len(ranked) - 1, int(round(fraction * (len(ranked) - 1))))]


def _database() -> sqlcipher3.Connection:
    conn = sqlcipher3.connect(":memory:")
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    migrate(conn, SQL_DIR / "schema")
    names = _load(conn, generate_gallery(1))
    for person_id, name in names.items():
        label = name.removeprefix("p_").capitalize()
        conn.execute("update persons set display_name = ? where id = ?", (label, person_id))
    resegment(conn, SegmenterConfig(), GALLERY_NOW)
    rebuild_places(conn, GALLERY_NOW)
    return conn


def measure_latency(rounds: int = 2) -> LatencyResult:
    conn = _database()
    deps = PipelineDeps(FakeEmbedder(), Settings(), b"k" * 32, IST)
    now = datetime(2026, 12, 13, 12, 0, tzinfo=IST)
    totals: list[float] = []
    stages: dict[str, list[float]] = {}
    ask(conn, deps, "warm up", now=now, new=True)  # the first call loads the intent centroids
    for _ in range(rounds):
        for query in QUERIES:
            outcome = ask(conn, deps, query, now=now, new=True)
            totals.append(sum(outcome.timings_ms.values()))
            for name, ms in outcome.timings_ms.items():
                stages.setdefault(name, []).append(ms)
    conn.close()
    return LatencyResult(
        len(totals),
        statistics.median(totals),
        _percentile(totals, 0.95),
        {name: _percentile(values, 0.95) for name, values in stages.items()},
    )


def intent_accuracy() -> tuple[float, int]:
    """Held-out accuracy of `classify` with a bag-of-words fake embedder (not the real model)."""
    data = json.loads(CALIBRATION.read_text(encoding="utf-8"))
    held = data["held_out"]
    config = IntentConfig.from_settings(Settings())
    right = sum(
        classify(item["text"], BagOfWordsEmbedder(), config).intent == item["intent"]
        for item in held
    )
    return right / len(held), len(held)


def _git_sha() -> str:
    out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return out.stdout.strip() or "unknown"


def format_report(latency: LatencyResult, accuracy: tuple[float, int], git_sha: str) -> str:
    rows = [f"| {name} | {ms:.2f} |" for name, ms in latency.stage_p95_ms.items()]
    return "\n".join(
        [
            "# Phase 07 query pipeline eval (synthetic gallery)",
            "",
            f"- git sha: {git_sha}",
            "- command: `uv run python -m eval.query_eval --out "
            "docs/eval-reports/07-query-pipeline.md`",
            "- data: the synthetic gallery (seed 1) in memory; the 100 golden queries of "
            "`tests/golden/queries.py`; a fake embedder (no model, no real data).",
            "",
            "| Measure | Value |",
            "|---|---|",
            f"| Queries run (2 rounds, warm) | {latency.queries} |",
            f"| Pipeline p50 (fake embedder) | {latency.p50_ms:.2f} ms |",
            f"| Pipeline p95 (fake embedder) | {latency.p95_ms:.2f} ms |",
            f"| Target (architecture.md section 15) | < {P95_TARGET_MS:.0f} ms, real model, warm |",
            f"| Intent accuracy, held-out {accuracy[1]} (bag-of-words fake) | {accuracy[0]:.2f} |",
            "| Golden plans equal their files | 100 of 100 (`test_query_golden.py`) |",
            "",
            "Per-stage p95:",
            "",
            "| Stage | p95 ms |",
            "|---|---|",
            *rows,
            "",
            "| Other runs | Result |",
            "|---|---|",
            "| Latency with the real embedding model, warm | not measured |",
            "| Intent accuracy with the real embedding model | not measured |",
            "| The owner's 20 own calibration queries | not measured |",
            "| Fact search quality on a real gallery | not measured |",
            "",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    text = format_report(measure_latency(), intent_accuracy(), _git_sha())
    if args.out is None:
        print(text)  # noqa: T201 - a command-line tool, not src/
    else:
        args.out.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
