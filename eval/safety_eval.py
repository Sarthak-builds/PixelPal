"""Safety checks for the success table: raw ID numbers, provenance, hard-forget residue (ADR 0016;
spec 09, ticket 9.11).

Data is synthetic: SPECIMEN cards with invalid checksums and a generated gallery. The checks reuse
the existing code: the Verhoeff check, `physical_sweep`, `ask`, `explain`, `forget_photo_conn`.
Nothing here writes to `src/`.

Run: uv run python -m eval.safety_eval --seed 1 --out <file>
"""

import argparse
import math
import re
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import sqlcipher3
from tests.golden.queries import QUERIES

from eval.documents_eval import HMAC_KEY, index_cards
from eval.generator.cards import Card, card_lines, generate_cards
from eval.query_eval import _database
from pixelpal.config import Settings
from pixelpal.db.connection import open_encrypted
from pixelpal.db.sql import load_sql
from pixelpal.db.writer import Writer
from pixelpal.memory.forget import compact, forget_photo_conn, physical_sweep
from pixelpal.memory.provenance import ProvenanceNode, explain
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.perception.id_docs import verhoeff_valid
from pixelpal.perception.ocr import FakeOcrEngine
from pixelpal.query.pipeline import PipelineDeps, ask

ENTITIES = 8
QUERY_COUNT = 100  # all golden queries
IST = ZoneInfo("Asia/Kolkata")
ASK_NOW = datetime(2026, 12, 13, 12, 0, tzinfo=IST)
FORGET_NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
HEX_HASH = re.compile(r"[0-9a-f]{64}")  # a content hash, a photo id: hex, not a number
DIGIT_RUN = re.compile(r"[0-9]{12,}")


@dataclass(frozen=True)
class SafetyResult:
    raw_id_numbers: int
    provenance_coverage: float
    answered: int
    forget_residue_tables: int


def _as_text(value: object) -> str:
    if isinstance(value, bytes):
        return value.decode("latin-1")
    return str(value)


def _has_valid_id_window(text: str) -> bool:
    if HEX_HASH.fullmatch(text):
        return False
    compact = re.sub(r"\s", "", text)
    return any(
        verhoeff_valid(run[i : i + 12])
        for run in DIGIT_RUN.findall(compact)
        for i in range(len(run) - 11)
    )


def _table_hits(name: str, rows: list[tuple[object, ...]]) -> int:
    # FTS shadow rows hold token ids as integers, not text (same rule as the test sweep).
    is_fts = name.startswith("fts_")
    return sum(
        _has_valid_id_window(_as_text(v))
        for row in rows
        for v in row
        if not (is_fts and isinstance(v, int))
    )


def count_raw_id_numbers(conn: sqlcipher3.Connection) -> int:
    """Cells, in any table or shadow table, that hold a Verhoeff-valid 12-digit run."""
    hits = 0
    for (name,) in conn.execute(load_sql("internal/select_table_names.sql")).fetchall():
        quoted = '"' + str(name).replace('"', '""') + '"'
        try:
            rows = conn.execute(f"select * from {quoted}").fetchall()  # noqa: S608
        except sqlcipher3.OperationalError:
            continue  # a virtual table that a plain select cannot read has no stored text
        hits += _table_hits(str(name), rows)
    return hits


def build_card_database(workdir: Path, seed: int) -> tuple[Path, str, dict[str, Card]]:
    """A migrated encrypted DB with the synthetic cards scanned, OCRed and classified."""
    workdir.mkdir(parents=True, exist_ok=True)
    cards = generate_cards(seed, ENTITIES)
    engine = FakeOcrEngine({c.data: card_lines(c) for c in cards})
    return index_cards(workdir, cards, engine)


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
    db_path, key, by_hash = build_card_database(workdir, seed)
    content_hash = next(iter(by_hash))
    with Writer(db_path, key) as writer:
        writer.submit(
            lambda c: forget_photo_conn(c, content_hash, now=FORGET_NOW, hmac_key=HMAC_KEY)
        ).result()
        compact(writer)
        return len(writer.submit(lambda c: physical_sweep(c, [content_hash])).result())


def run_safety(seed: int) -> SafetyResult:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        db_path, key, _ = build_card_database(root / "sweep", seed)
        conn = open_encrypted(db_path, key)
        try:
            raw = count_raw_id_numbers(conn)
        finally:
            conn.close()
        coverage, answered = provenance_coverage()
        residue = forget_residue_tables(root / "forget", seed)
    return SafetyResult(raw, coverage, answered, residue)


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
            f"| Raw ID numbers in the database (Verhoeff sweep) | {result.raw_id_numbers} | 0 |",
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
