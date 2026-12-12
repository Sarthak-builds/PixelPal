---
status: accepted
---
# Evaluation method

**Layers are tested apart.** The memory layer (episodes, facts, queries) is evaluated on synthetic L0 observations injected directly: fake EXIF, GPS, face vectors, and OCR text. No images and no models. Perception models are evaluated on their own sets: the owner's private labelled faces and the fake specimen cards. This avoids a face dataset. DigiFace-1M is non-commercial research only under a custom license; the LICENSE file was not read, so its terms are not verified. A small end-to-end run (500 to 1k photos) uses real synthetic images.

**Scale.** Latency and scale runs at 10k, 50k, and 100k photos use injected observations and random unit vectors. Targets: query p95 < 500 ms and vector search p95 < 150 ms on 100k rows, measured on the owner's machine.

**Questions.** Template-generated in eight categories: who-with, when-last, document fetch, aggregate count, temporal order, knowledge update, abstention, and `about_entity` (graph search, ADR 0012). Split by persona or month, never at random.

**Arms.** A0 metadata SQL · A1 image vectors · A2 + OCR and FTS · A3 + faces · A4 + episodes · A5 full memory. LLM baselines B1 and B2 move to phase 10. Hypotheses are written in `docs/eval-reports/` before any run: OCR drives documents, faces drive who-with, episodes plus SQL drive counts and when-last.

**What "beats" means.** At least 100 questions per category. Report the difference between arms with a 95% bootstrap interval, not a p-value. Goal 4 is proven only if the interval for A5 over A1 stays above zero on count and when-last questions. Otherwise we report the result as it is.

**Metric code.** We write the metrics ourselves (BCubed, merge rate, Boundary F1 at ±15 min, Jaccard, recall@k, MRR, nDCG). No `segeval` and no `scikit-learn` for now. Dev tools approved: `pytest`, `hypothesis`, `syrupy`, `ruff`, `mypy`. `scikit-learn` is added later only if phase 05 needs DBSCAN, and then the owner is asked.

**CI tiers.** Tier 1, every push, under 2 minutes: lint, types, unit and property tests. Tier 2, every PR, under 10 minutes: a 500-photo smoke eval on injected observations, with gates. Tiers 3 (full eval) and 4 (private set) run only on the owner's machine: GitHub runners have no GPU and no private data.

**Private data.** The private real set (100 to 300 questions, hashed photo ids) and the labelled faces are git-ignored and stay outside the repo. Only aggregate numbers are committed. A report never holds a name, a path, a document number, or a photo id.

**Results.** Each run is versioned JSON (git sha, seed, model hashes, metrics) plus `run.jsonl` per arm. Reports go to `docs/eval-reports/`. A metric in `project-overview.md` is filled only from a report, with a link. A failed gate is reported as failed. A gate or target changes only through an ADR.

**Generator.** It grows with each phase. Phase 01: timeline and EXIF. Phase 03: face vectors. Phase 04: documents. Phase 05: places and episodes. Each phase adds its ground truth and one gate to the smoke eval.
