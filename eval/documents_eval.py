"""Per-type document F1 and entity dedup accuracy on fake SPECIMEN cards (ADR 0016; spec 04, 4.5).

No real data. Cards come from `eval.generator.cards` (made-up names, SPECIMEN watermark, numbers
that belong to no one). They go through the real stages: `OcrStage`, then `DocStage`, in a migrated
encrypted DB. The report holds only measured numbers.

Engines:
- `fake`: `FakeOcrEngine` returns the text the generator drew on each card. It measures the
  classifier and the entity link (CI-safe, no model).
- `rapidocr`: the real engine (`uv sync --extra ocr`). It also measures OCR on the rendered pixels.

Real cards are `not measured`: the owner runs a local test on real cards.

Run: uv run python -m eval.documents_eval --engine fake --seed 1 --entities 40 --noise easy
"""

import argparse
import asyncio
import hashlib
import os
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from eval.generator.cards import (
    _NUMBER_CAPTION,
    _TITLES,
    DOC_TYPES,
    EASY,
    HARD,
    Card,
    Noise,
    _shown,
    generate_cards,
)
from eval.metrics.documents import ClassScore, dedup_accuracy, detection_scores, macro_f1
from pixelpal.config import Settings
from pixelpal.db.connection import open_encrypted
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.ingest.jobs import OCR_MODEL_ID, STAGE_OCR, enqueue
from pixelpal.ingest.scanner import scan_folders
from pixelpal.ingest.stages import DocStage, EmbedImgStage, OcrStage
from pixelpal.ingest.workers import run_stage
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.perception.id_docs import DocParams
from pixelpal.perception.ocr import FakeOcrEngine, OcrEngine, RapidOcrEngine

LONG_AGO = 1_577_836_800  # 1 January 2020: old enough for the scanner to take the file
HMAC_KEY = b"eval-hmac-key-not-a-secret"
NOISES = {"easy": EASY, "hard": HARD}


@dataclass(frozen=True)
class DocumentsResult:
    seed: int
    entities: int
    cards: int
    noise: str
    engine: str
    scores: dict[str, ClassScore]
    macro: float
    dedup: float


class _MemoryKeyStore:
    def __init__(self) -> None:
        self.key: str | None = None

    def get_key(self) -> str | None:
        return self.key

    def set_key(self, key_hex: str) -> None:
        self.key = key_hex


def card_lines(card: Card) -> list[str]:
    """The text the generator drew on a card (name and date are left out: they are not read)."""
    lines = ["NOT A REAL DOCUMENT", _TITLES[card.doc_type]]
    if card.side == "back":
        lines.append("Address: 1 Test Lane, Sampletown")
    caption = _NUMBER_CAPTION[card.doc_type]
    if caption and card.side == "front":
        lines.append(caption)
    lines.append(_shown(card.doc_type, card.number))
    return lines


def index_cards(
    workdir: Path, cards: list[Card], engine: OcrEngine
) -> tuple[Path, str, dict[str, Card]]:
    """Scan, OCR and classify the cards. Returns the DB path, its key and card by content hash."""
    folder = workdir / "cards"
    folder.mkdir()
    for card in cards:
        path = folder / card.filename
        path.write_bytes(card.data)
        os.utime(path, (LONG_AGO, LONG_AGO))
    db_path, store = workdir / "eval.db", _MemoryKeyStore()
    init_database(db_path, SQL_DIR / "schema", store)
    assert store.key is not None
    now = datetime.now(UTC)
    settings = Settings()
    ocr = OcrStage(
        engine=engine, hmac_key=HMAC_KEY, min_boxes=settings.ocr_min_boxes, now=lambda: now
    )
    docs = DocStage(
        embedder=FakeEmbedder(),
        prompt=settings.docs_prototype_prompt,
        params=DocParams.from_settings(settings),
        now=lambda: now,
        blur_radius=settings.thumb_blur_radius,
    )
    with Writer(db_path, store.key) as writer:
        scan_folders([folder], writer, now)

        def queue(conn: object) -> None:
            for (content_hash,) in conn.execute("select content_hash from photos").fetchall():  # type: ignore[attr-defined]
                enqueue(conn, content_hash, STAGE_OCR, OCR_MODEL_ID, now)  # type: ignore[arg-type]

        writer.submit(queue).result()  # type: ignore[arg-type]
        asyncio.run(run_stage(writer, EmbedImgStage(embedder=FakeEmbedder()), lambda: now))
        asyncio.run(run_stage(writer, ocr, lambda: now))
        asyncio.run(run_stage(writer, docs, lambda: now))
    by_hash = {hashlib.sha256(card.data).hexdigest(): card for card in cards}
    return db_path, store.key, by_hash


def score_index(
    db_path: Path, key: str, by_hash: dict[str, Card]
) -> tuple[dict[str, ClassScore], float, float]:
    conn = open_encrypted(db_path, key)
    try:
        detected = dict(conn.execute("select content_hash, doc_type from doc_detections"))
        entity = dict(conn.execute("select content_hash, document_id from document_photos"))
    finally:
        conn.close()
    hashes = list(by_hash)
    truth = [by_hash[h].doc_type for h in hashes]
    scores = detection_scores(truth, [detected.get(h) for h in hashes])
    # A card with no entity gets its own id, so a missing link counts as a wrong entity.
    entity_ids = [entity.get(h, f"none-{h}") for h in hashes]
    dedup = dedup_accuracy([by_hash[h].number_label for h in hashes], entity_ids)
    return scores, macro_f1(scores), dedup


def run_documents(
    workdir: Path, seed: int, entities: int, noise_name: str, engine_name: str
) -> DocumentsResult:
    noise: Noise = NOISES[noise_name]
    cards = generate_cards(seed, entities, noise=noise)
    engine: OcrEngine
    if engine_name == "fake":
        engine = FakeOcrEngine({c.data: card_lines(c) for c in cards})
    else:
        engine = RapidOcrEngine(Settings())
    db_path, key, by_hash = index_cards(workdir, cards, engine)
    scores, macro, dedup = score_index(db_path, key, by_hash)
    return DocumentsResult(
        seed, entities, len(cards), noise_name, engine_name, scores, macro, dedup
    )


def _section(result: DocumentsResult, command: str) -> str:
    rows = "\n".join(
        f"| {label} | {s.precision:.3f} | {s.recall:.3f} | {s.f1:.3f} | {s.support} |"
        for label, s in sorted(result.scores.items())
        if s.support > 0 or label in DOC_TYPES
    )
    return f"""## Engine `{result.engine}`, noise `{result.noise}`

- command: `{command}`
- seed: {result.seed}, entities: {result.entities}, cards: {result.cards}

| Type | Precision | Recall | F1 | Support |
|---|---|---|---|---|
{rows}

- macro F1: {result.macro:.3f}
- dedup accuracy (number label vs entity id): {result.dedup:.3f}
"""


def format_report(runs: list[tuple[DocumentsResult, str]], git_sha: str) -> str:
    sections = "\n".join(_section(result, command) for result, command in runs)
    ran = {(r.engine, r.noise) for r, _ in runs}
    missing = [
        f"| {engine} engine, {noise} noise | not measured |"
        for engine in ("fake", "rapidocr")
        for noise in sorted(NOISES)
        if (engine, noise) not in ran
    ]
    table = "\n".join(missing)
    return f"""# Phase 04 documents eval (fake SPECIMEN cards)

- date: {datetime.now(UTC).date()}
- git sha: {git_sha}
- data: Pillow-rendered fake cards (SPECIMEN watermark, made-up names, numbers of no one).
  No real data. Embedder: `FakeEmbedder`.

{sections}
| Other runs | Result |
|---|---|
| Real cards (the owner's own, local test) | not measured |
{table}

The `fake` engine returns the text the generator drew. It measures the classifier and the entity
link, not OCR. Only a `rapidocr` run measures OCR on the rendered pixels.
"""


def _git_sha() -> str:
    out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return out.stdout.strip() or "unknown"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=["fake", "rapidocr", "both"], default="fake")
    parser.add_argument("--noise", choices=sorted(NOISES), default="easy")
    parser.add_argument("--entities", type=int, default=40)
    parser.add_argument("--rapidocr-entities", type=int, default=8)  # the real engine is slow
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path, default=Path("docs/eval-reports/phase-04-documents.md"))
    args = parser.parse_args()
    engines = ["fake", "rapidocr"] if args.engine == "both" else [args.engine]
    runs: list[tuple[DocumentsResult, str]] = []
    for engine in engines:
        entities = args.rapidocr_entities if engine == "rapidocr" else args.entities
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            result = run_documents(Path(tmp), args.seed, entities, args.noise, engine)
        command = (
            f"uv run python -m eval.documents_eval --engine {engine} --noise {args.noise} "
            f"--entities {entities} --seed {args.seed}"
        )
        runs.append((result, command))
    text = format_report(runs, _git_sha())
    args.out.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
