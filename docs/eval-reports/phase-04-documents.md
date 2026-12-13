# Phase 04 documents eval (fake SPECIMEN cards)

- date: 2026-12-13
- git sha: 3823aad
- data: Pillow-rendered fake cards (SPECIMEN watermark, made-up names, numbers of no one).
  No real data. Embedder: `FakeEmbedder`.

## Engine `fake`, noise `easy`

- command: `uv run python -m eval.documents_eval --engine fake --noise easy --entities 40 --seed 1`
- seed: 1, entities: 40, cards: 50

| Type | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| aadhaar | 1.000 | 1.000 | 1.000 | 20 |
| driving_licence | 1.000 | 1.000 | 1.000 | 10 |
| pan | 1.000 | 1.000 | 1.000 | 10 |
| passport | 1.000 | 1.000 | 1.000 | 10 |

- macro F1: 1.000
- dedup accuracy (number label vs entity id): 1.000

## Engine `rapidocr`, noise `easy`

- command: `uv run python -m eval.documents_eval --engine rapidocr --noise easy --entities 8 --seed 1`
- seed: 1, entities: 8, cards: 10

| Type | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| aadhaar | 1.000 | 1.000 | 1.000 | 4 |
| driving_licence | 1.000 | 1.000 | 1.000 | 2 |
| pan | 1.000 | 1.000 | 1.000 | 2 |
| passport | 1.000 | 1.000 | 1.000 | 2 |

- macro F1: 1.000
- dedup accuracy (number label vs entity id): 1.000

| Other runs | Result |
|---|---|
| Real cards (the owner's own, local test) | not measured |
| fake engine, hard noise | not measured |
| rapidocr engine, hard noise | not measured |

The `fake` engine returns the text the generator drew. It measures the classifier and the entity
link, not OCR. Only a `rapidocr` run measures OCR on the rendered pixels.
