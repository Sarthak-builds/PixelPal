---
status: accepted
---
# Packaging and licence

**Decision (owner, 2026-12-24).** The project is open source under Apache-2.0. Release 1 installs with `uv tool install`. Models download on first run to a folder the owner can set; the app itself stays small before the model download. A Windows installer (PyInstaller plus Inno Setup, models still downloaded on first run) comes in release 2, after the app size is measured. The main audience is AI engineers and memory startups. A public eval report ships with release 1.

**Why.** Python users install with one command and read the code. A packaged installer costs weeks and is not needed to prove the idea. Apache-2.0 is the licence memory startups trust most and matches the licence of the chosen models.

**Consequences.**
- Known limit from phase 01: `sql/` sits outside `src/`, so a built wheel misses it. Fix before the first release (move `sql/` into the package).
- Sizes: only the model sizes are known (ADR 0031). Python, wheels and installer sizes are `not measured`.
- Optional packs (OCR, reranker, NER, accuracy embedder) download on demand and are listed in `pp doctor`.
- A licence audit of all dependencies is a task of the release phase.
