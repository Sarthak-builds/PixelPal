"""Safety checks for the success table: provenance and hard-forget residue (ADR 0016; spec 09,
ticket 9.11; ADR 0024).

Data is synthetic: a generated gallery of photos (no documents, no text). The checks reuse the
existing code: `physical_sweep`, `ask`, `explain`, `forget_photo_conn`. Nothing here writes to
`src/`.

Run: uv run python -m eval.safety_eval --seed 1 --out <file>
"""

import argparse
import math
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from tests.golden.queries import QUERIES

from eval._common import MemoryKeyStore
from eval.generator.world import generate_world
from eval.query_eval import _database
from eval.world_db import Populate, load_world
from pixelpal.config import Settings
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.memory.forget import compact, forget_photo_conn, physical_sweep
from pixelpal.memory.provenance import ProvenanceNode, explain
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.query.pipeline import PipelineDeps, ask

HMAC_KEY = b"eval-hmac-key-not-a-secret"
PHOTOS = 200  # the synthetic gallery for the forget check
QUERY_COUNT = 100  # all golden queries
IST = ZoneInfo("Asia/Kolkata")
ASK_NOW = datetime(2026, 12, 13, 12, 0, tzinfo=IST)
FORGET_NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)


@dataclass(frozen=True)
class SafetyResult:
    provenance_coverage: float
    answered: int
    forget_residue_tables: int


def build_photo_database(workdir: Path, seed: int) -> tuple[Path, str, str]:
    """A migrated encrypted DB with a synthetic gallery. Returns its path, key and a photo hash."""
    workdir.mkdir(parents=True, exist_ok=True)
    db_path, store = workdir / "eval.db", MemoryKeyStore()
    init_database(db_path, SQL_DIR / "schema", store)
    assert store.key is not None
    world = generate_world(seed, photos=PHOTOS)
    with Writer(db_path, store.key) as writer:
        writer.submit(lambda c: load_world(c, world, Populate(faces=True, places=True))).result()
    return db_path, store.key, world.photos[0].content_id


def _has_gap(node: ProvenanceNode) -> bool:
    return node.gap or any(_has_gap(child) for child in node.children)


def provenance_coverage() -> tuple[float, int]:
    """Share of answers whose provenance tree has no gap at any node.

    An abstention has an empty tree (nothing to trace) and is left out. The share is NaN when
    no answer is traceable. A whole-tree check is stricter than the root check in the brief.
    """
    conn = _database()
    deps = PipelineDeps(FakeEmbedder(), Settings(), b"k" * 32, IST)
    answered = covered = 0
    try:
        for query in QUERIES[:QUERY_COUNT]:
            answer = ask(conn, deps, query, now=ASK_NOW, new=True).answer
            if answer.provenance_id is None:
                answered += 1  # an answer with no id cannot be traced: not covered
                continue
            root = explain(conn, "answer", str(answer.provenance_id)).root
            if not root.children:
                continue  # abstention
            answered += 1
            if not _has_gap(root):
                covered += 1
    finally:
        conn.close()
    return (covered / answered if answered else math.nan), answered


def forget_residue_tables(workdir: Path, seed: int) -> int:
    """Forget one photo in a fresh DB, compact, then count the tables that still hold its hash."""
    db_path, key, content_hash = build_photo_database(workdir, seed)
    with Writer(db_path, key) as writer:
        writer.submit(
            lambda c: forget_photo_conn(c, content_hash, now=FORGET_NOW, hmac_key=HMAC_KEY)
        ).result()
        compact(writer)
        return len(writer.submit(lambda c: physical_sweep(c, [content_hash])).result())


def run_safety(seed: int) -> SafetyResult:
    with tempfile.TemporaryDirectory() as tmp:
        coverage, answered = provenance_coverage()
        residue = forget_residue_tables(Path(tmp), seed)
    return SafetyResult(coverage, answered, residue)


def format_report(result: SafetyResult) -> str:
    coverage = (
        "not measured"
        if math.isnan(result.provenance_coverage)
        else f"{result.provenance_coverage:.3f}"
    )
    return "\n".join(
        [
            "# Phase 09 safety checks (synthetic data)",
            "",
            "| Check | Result | Target |",
            "|---|---|---|",
            f"| Provenance coverage of answers with photos | {coverage} | 1.000 |",
            f"| Answers traced (abstentions left out) | {result.answered} | - |",
            f"| Tables that hold a forgotten photo after compaction | "
            f"{result.forget_residue_tables} | 0 |",
            "",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    text = format_report(run_safety(args.seed))
    if args.out is None:
        print(text)  # noqa: T201 - a command-line tool, not src/
    else:
        args.out.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
