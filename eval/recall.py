"""Recall@10 of `search_photos` on fake SPECIMEN text cards (ADR 0016; spec 02-search, 2.6).

No real data. Each card is a Pillow image with a SPECIMEN mark, one unique word and a fake
12-digit number that fails the Verhoeff check. OCR and the embedder are fakes, so the numbers
measure the text path (OCR text -> FTS5) only. Image-vector recall on real images needs the
real model and the owner's approved images: it is `not measured`.

Run: uv run python -m eval.recall --cards 200 --seed 1 --out docs/eval-reports/phase-02-recall.md
"""

import argparse
import asyncio
import hashlib
import io
import os
import random
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from PIL import Image, ImageDraw

from pixelpal.config import Settings
from pixelpal.db.connection import open_encrypted
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.ingest.scanner import scan_folders
from pixelpal.ingest.stages import EmbedImgStage, EmbedTxtStage, ExifStage, OcrStage
from pixelpal.ingest.workers import run_stage
from pixelpal.memory.service import search_photos
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.perception.id_docs import verhoeff_valid
from pixelpal.perception.ocr import FakeOcrEngine
from pixelpal.query.find_photos import SearchFilters

TOP_K = 10
LONG_AGO = 1_577_836_800  # 1 January 2020: old enough for the scanner to take the file
_SYLLABLES = [c + v for c in "bdfgklmnprstvz" for v in "aeiou"]
_HMAC_KEY = b"eval-hmac-key-not-a-secret"


@dataclass(frozen=True)
class Card:
    keyword: str  # the unique word the query asks for
    lines: tuple[str, ...]  # what the fake OCR "reads"


@dataclass(frozen=True)
class RecallResult:
    cards: int
    seed: int
    recall_fts: float  # text arm alone (weights 1, 0, 0)
    recall_hybrid_fake: float  # all three arms; the vectors are random fakes (a noise control)


class _MemoryKeyStore:
    def __init__(self) -> None:
        self.key: str | None = None

    def get_key(self) -> str | None:
        return self.key

    def set_key(self, key_hex: str) -> None:
        self.key = key_hex


def _fake_number(rng: random.Random) -> str:
    while True:
        digits = "".join(rng.choice("0123456789") for _ in range(12))
        if digits[0] in "23456789" and not verhoeff_valid(digits):
            return f"{digits[:4]} {digits[4:8]} {digits[8:]}"


def make_cards(seed: int, count: int) -> list[Card]:
    rng = random.Random(seed)  # local generator: no global state
    words: set[str] = set()
    cards: list[Card] = []
    while len(cards) < count:
        word = "".join(rng.choice(_SYLLABLES) for _ in range(4))
        if word in words:
            continue
        words.add(word)
        lines = ("SPECIMEN", f"Name {word}", f"UID {_fake_number(rng)}", "not valid for use")
        cards.append(Card(keyword=word, lines=lines))
    return cards


def render_card(card: Card) -> bytes:
    image = Image.new("RGB", (480, 220), (250, 250, 240))
    draw = ImageDraw.Draw(image)
    for row, line in enumerate(card.lines):
        colour = (180, 20, 20) if line == "SPECIMEN" else (20, 20, 20)
        draw.text((20, 20 + row * 40), line, fill=colour)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def _index(workdir: Path, cards: list[Card], images: list[bytes]) -> tuple[Path, str]:
    folder = workdir / "cards"
    folder.mkdir()
    for index, data in enumerate(images):
        path = folder / f"card_{index:04d}.png"
        path.write_bytes(data)
        os.utime(path, (LONG_AGO, LONG_AGO))
    db_path, store = workdir / "eval.db", _MemoryKeyStore()
    init_database(db_path, SQL_DIR / "schema", store)
    assert store.key is not None
    engine = FakeOcrEngine({data: list(c.lines) for c, data in zip(cards, images, strict=True)})
    embedder, now = FakeEmbedder(), (lambda: datetime.now(UTC))
    with Writer(db_path, store.key) as writer:
        scan_folders([folder], writer, now())
        asyncio.run(run_stage(writer, ExifStage(home_tz="Asia/Kolkata"), now))
        asyncio.run(run_stage(writer, EmbedImgStage(embedder=embedder), now))
        ocr = OcrStage(engine=engine, hmac_key=_HMAC_KEY, min_boxes=3, now=now)
        asyncio.run(run_stage(writer, ocr, now))
        asyncio.run(run_stage(writer, EmbedTxtStage(embedder=embedder), now))
    return db_path, store.key


def run_recall(workdir: Path, seed: int, count: int) -> RecallResult:
    cards = make_cards(seed, count)
    images = [render_card(c) for c in cards]
    db_path, key = _index(workdir, cards, images)
    truth = [hashlib.sha256(data).hexdigest() for data in images]
    conn = open_encrypted(db_path, key)
    try:
        fts_only = Settings(search_limit=TOP_K, search_rrf_weights=[1.0, 0.0, 0.0])
        hybrid = Settings(search_limit=TOP_K)
        scores = []
        for settings in (fts_only, hybrid):
            found = 0
            for card, content_hash in zip(cards, truth, strict=True):
                results = search_photos(
                    conn, FakeEmbedder(), card.keyword, SearchFilters(), settings
                )
                found += content_hash in [r.content_hash for r in results]
            scores.append(found / count)
    finally:
        conn.close()
    return RecallResult(cards=count, seed=seed, recall_fts=scores[0], recall_hybrid_fake=scores[1])


def format_report(result: RecallResult, git_sha: str) -> str:
    return f"""# Phase 02 recall@10 (fake SPECIMEN cards)

- date: {datetime.now(UTC).date()}
- git sha: {git_sha}
- seed: {result.seed}, cards: {result.cards}
- data: Pillow-rendered fake cards. One unique word each. Fake 12-digit numbers that fail the
  Verhoeff check. No real data.
- OCR: `FakeOcrEngine` (returns the known lines). Embedder: `FakeEmbedder` (random unit vectors).
- query: the unique word of a card. hit: the card is in the top {TOP_K}.

| Arm | What it measures | recall@{TOP_K} |
|---|---|---|
| Text only (FTS5, weights 1, 0, 0) | OCR text -> FTS path | {result.recall_fts:.3f} |
| Hybrid, fake vectors (weights 1, 1, 1) | noise control | {result.recall_hybrid_fake:.3f} |
| Image vectors, real model, real images | A2 arm | not measured |
| Text vectors, real model | A2 arm | not measured |
| Real OCR (RapidOCR) on rendered cards | OCR quality | not measured |

The hybrid row is a control, not a quality claim: the fake vectors carry no meaning.
"""


def _git_sha() -> str:
    out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return out.stdout.strip() or "unknown"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cards", type=int, default=200)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path, default=Path("docs/eval-reports/phase-02-recall.md"))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        result = run_recall(Path(tmp), args.seed, args.cards)
    args.out.write_text(format_report(result, _git_sha()), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
