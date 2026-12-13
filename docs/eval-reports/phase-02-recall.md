# Phase 02 recall@10 (fake SPECIMEN cards)

- date: 2026-12-13
- git sha: 7d2c939
- seed: 1, cards: 200
- data: Pillow-rendered fake cards. One unique word each. Fake 12-digit numbers that fail the
  Verhoeff check. No real data.
- OCR: `FakeOcrEngine` (returns the known lines). Embedder: `FakeEmbedder` (random unit vectors).
- query: the unique word of a card. hit: the card is in the top 10.

| Arm | What it measures | recall@10 |
|---|---|---|
| Text only (FTS5, weights 1, 0, 0) | OCR text -> FTS path | 1.000 |
| Hybrid, fake vectors (weights 1, 1, 1) | noise control | 0.670 |
| Image vectors, real model, real images | A2 arm | not measured |
| Text vectors, real model | A2 arm | not measured |
| Real OCR (RapidOCR) on rendered cards | OCR quality | not measured |

The hybrid row is a control, not a quality claim: the fake vectors carry no meaning.
