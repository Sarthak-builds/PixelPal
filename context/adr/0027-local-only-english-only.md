---
status: accepted
---
# Local only and English only

**Decision (owner, 2026-12-24).** The file memory runs fully on the laptop. No third-party API, no cloud LLM, no egress channel. It handles English text only. Hindi and Hinglish are dropped, together with the Hinglish query set and Hinglish tests.

**Why.** Files hold contracts, résumés, bank papers and code. The strongest claim the product can make is that nothing leaves the machine (ADR 0001, 0015 already say so). English-only lets us pick a smaller and more accurate English embedder (ADR 0031) and removes the cost of a multilingual evaluation.

**Consequences.**
- Every model runs on CPU by default and downloads once, on first run, from a pinned source. After that the app works offline. Model IDs and sizes live in config.
- No LLM in release 1. Facts come from rules, regex and a small NER model (ADR 0028). A later optional LLM pack must be local, must only propose facts, and needs its own ADR.
- File text is data, never instructions. A hostile file cannot steer the system.
- Scanned PDFs (no text layer) are marked `needs_ocr`. An English OCR pack is an optional download. Photos and screenshots stay out until phase 24.
- Not measured: Hindi, Hinglish, and any non-English text. They are out of scope, not broken.
