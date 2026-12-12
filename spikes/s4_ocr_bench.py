"""Spike S4 benchmark: OCR recall and speed on 20 fake cards. Throwaway.

Prints counts and booleans only; raw OCR text never reaches the log (ADR 0009).
"""
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

from s4_cards import make_cards
from s4_ocr import _engine, fields_found, read_lines

ENGINES = tuple(sys.argv[1].split(",")) if len(sys.argv) > 1 else ("rapidocr", "paddleocr")
AADHAAR_ONLY = "--aadhaar-only" in sys.argv


def bench(engine: str, cards: list) -> None:
    start = time.perf_counter()
    _engine(engine)
    print(f"{engine} init_s={time.perf_counter() - start:.1f}", flush=True)
    hits: dict[str, list[bool]] = defaultdict(list)
    seconds = []
    for card in cards:
        t = time.perf_counter()
        lines = read_lines(engine, card.path)
        seconds.append(time.perf_counter() - t)
        group = "photo" if card.photographed else "clean"
        for field, ok in fields_found(card, lines).items():
            hits[f"{group}:{field}"].append(ok)
            hits[f"all:{field}"].append(ok)
    print(f"{engine} per_card_s mean={sum(seconds) / len(seconds):.1f} max={max(seconds):.1f}", flush=True)
    for key in sorted(hits):
        found = sum(hits[key])
        print(f"{engine} recall {key} {found}/{len(hits[key])}", flush=True)


if __name__ == "__main__":
    cards = make_cards(Path(tempfile.mkdtemp()), seed=11, count=20)
    print(f"cards={len(cards)} clean={sum(not c.photographed for c in cards)} "
          f"photo={sum(c.photographed for c in cards)}", flush=True)
    if AADHAAR_ONLY:
        cards = [c for c in cards if c.kind == "aadhaar"]
        print(f"aadhaar_only cards={len(cards)}", flush=True)
    for name in ENGINES:
        bench(name, cards)
    print("DONE", flush=True)
