# Progress Tracker

updated: 2026-12-13
phase: 06 Facts, provenance, consolidation, deletion (built on the code side; uncommitted)
spec: context/feature-specs/06-facts-provenance-deletion.md
task: all 13 tickets built (wave A and B). Next: the owner reviews, approves the one bulk commit, then push and PR. Phase 07 (query pipeline) needs a grill first.
branch: phase/06-facts-provenance-deletion (worktree D:\PixelPal\wt-phase06; merged with main after phase 05)
status: phases 00 to 05 closed on the code side; phase 06 built (not committed). Owner runs open: real faces (S3, merge rate), real models (phase 02), real cards (phase 04). Owner decisions open: `other`-type photos cannot be revealed; passport and licence patterns mask all OCR text.

## Next
1. **Owner:** (a) on your machine: `uv sync --extra faces --extra embed --extra ocr`, then the integration tests, S3, the local merge-rate check on your labelled faces, and a local test on real ID cards (phase 04; real-card results are `not measured`); (b) decisions open: recall fix for face fragmentation (second merge-proposal pass in `pp consolidate`; synthetic recall is 0.38 to 0.45), `other`-type photos blurred but not revealable, passport and licence patterns mask all OCR text; (c) free space on C: and move the page file to D: (user variables point temp, uv cache, venv and `PP_DB_PATH` to D:); delete `C:\Workspace\PixelPal\.venv` (a hook blocks the agent). Phase 02 items spaced-run masking and stale text vector are done (ticket 4.1).
2. **Owner, S3 (SFace threshold):** the tool is built (`spikes/s3_*.py`, 10 tests pass on synthetic data). Run the 3 steps in `spikes/s3_results.md`: extract, label about 200 faces into folders, sweep. Paste the `S3` lines back. Real faces stay on the owner's machine; the agent never reads them.
3. **Owner, S5:** review the 24 expected answers in `spikes/test_s5_dates.py` (they are the agent's defaults for product decisions such as "last week = Monday to Sunday").
4. **Owner, task 0.7:** finalise the ADRs from the drafts at the end of `spikes/s1_results.md` to `s6_results.md`. Main points: S4 adds Hindi (a Devanagari model is needed) and is weak evidence on engine order, so ADR 0009's order stays until a real-card test; S6 prefers `pywebview` only because it can show our HTML (new dependency); S5 keeps own-rules-first and needs `languages=["en","hi"]`; S2 limits the vision budget to 280.
5. Phase 05 is merged (spec `context/feature-specs/05-places-episodes.md`, ADR 0018, report `docs/eval-reports/05-places-episodes.md`). **Owner:** (a) download GeoNames and OSM dumps, build the reference file with `scripts/build_reference.py`, set `PP_PLACES_REFERENCE_PATH`, and run `pp scan`, `pp index`, `pp episodes`, `pp places` on your gallery (real numbers are `not measured`); (b) decide: OSM polygon centroids in the reference build (parks and many cafes are polygons; today only Points are kept; recommended as a small follow-up ticket); (c) answer the home card in `pp review` when it appears. Later grill: phase 11 (Android).
6. `/teach` workspace is in `docs/learning/`. Lesson 1 waits for the owner. Teach the memory layer before phases 03 to 06.
7. Phase 01: 10 tickets are published in `context/feature-specs/01-foundations.md` (owner approved the breakdown on 2026-12-13). Start with 1.1 (repo, config, CI): the agent plans it and waits for approval. Tickets 1.1 and 1.2 run interactively. Standing approval for the trial: after 1.2, tickets 1.3, 1.4, 1.9 may run as sub-agents via `/implement-spec`; sub-agents may commit on worktree branches and merge into `phase/01-foundations`. Pushes, PRs, and `main` need the owner's yes each time. Tickets 1.5 and 1.10 are the owner's (`You-test`).
8. **Owner, phase 06:** review the uncommitted work in `D:\PixelPal\wt-phase06` (`git status`), then approve one commit, a push, and a PR. Decisions to confirm: (a) wave B defaults (a forget deletes every dependent fact and episode, then `pp consolidate` rebuilds them); (b) `support_count` is a recomputed total, not a sum (ADR 0019); (c) `confirm_fact` only lifts a block, it does not raise trust. Run `pp forget` and `pp facts` on a copy of your real DB (real numbers are `not measured`). The worktree branch `phase/06-facts-provenance-deletion` has the phase 05 merge commit and the spec commit already.

## Blockers
- Phase 05 known limits (not defects): the home card key is the earliest night photo, so an older photo scanned later can change the key and ask again; undoing `set_place` brings the derived place back at the next `pp index`, not at once; the `0021` rebuild of `review_items` resets its id counter to the max id; `mypy eval` has an old error at `eval/recall.py:105` (outside the `mypy src` gate); the locality radius (5000 m) and `home` `min_samples` (3) are unmeasured start values; the segmenter misses one gallery boundary by design (gap ratio about 5, rule needs 17).
- Notes from the wave-2 review (not defects): `pp doctor` does not yet check CUDA/bf16, `pillow-heif` or model file hashes (ADR 0010 lists them; they come with the phases that use them). `MIN_FREE_GB = 2` is a start value. The backup-failure test uses `monkeypatch.setattr` (a stub), not a fake (CLAUDE.md §8); a fake needs a new parameter in `backup_database`, owner to decide.
- Ticket 1.7 must know: an edited file leaves its old photo with a `pending` job and no present file. The worker leaves such a job `pending`; it does not fail it (spec 1.7). A file with a future modified time waits until the clock catches up (accepted).
- Another project on this machine (ExcelRAG) has a `pytest` run that has been going for hours and slows ours. Not ours; the owner may want to check it.
- Approved dependencies so far: `sqlcipher3-wheels`, `keyring`, `typer`, `pydantic-settings`, `sqlite-vec`, `tzdata` (runtime); `pytest`, `pytest-cov`, `ruff`, `mypy`, `hypothesis` (dev). Phase 02 (owner approved 2026-12-13): `numpy` (runtime); extra `embed`: `sentence-transformers`, `torch`, `torchvision`; extra `ocr`: `rapidocr`, `onnxruntime`.
- Known limit (ticket 1.2): `sql/` sits outside `src/`, so a built wheel would not contain it. Run from the repo with `uv run` (editable install). Fix when packaging is decided.
- Open decision (ticket 1.2): `pp init` refuses when the DB file exists, but if only a key is in the keyring (DB missing), a new `pp init` replaces that key. Safe if the DB was deleted on purpose; unsafe if the DB moved (`PP_DB_PATH`). The owner decides; `pp recover` (ticket 1.11) is related.
- ADRs 0001–0016 are final. Spike results change or confirm some: S1 (option A passed) ADR 0005; S2, S4 ADR 0009; S5 ADR 0014; S6 ADR 0015. S3 is open.
- The 4 GB GPU and C: space: never run GPU jobs in parallel or at large batch sizes. S2 filled the page file on C:. Models and venv live on D: (`D:\pixelpal-cache`).
- Task modes changed by the owner: S4, S5, S6 were run in mode AI on 2026-12-13 (S5 was `You-test`). The owner also approved in chat: `paddlepaddle`, `paddleocr`, `rapidocr`, `onnxruntime`, `pywebview` (spike only), and `dateparser` (ADR 0014).
- S4 results are weak evidence for ADR 0009 (easy generated cards; engines tie on accuracy). S6 timings for A and B are not comparable. S5 has 12 rows red by design until phase 07.

## Phase status
| Phase | Name | Status |
|---|---|---|
| 00 | Spikes and ADRs | code merged (S1–S6); S3 real run and ADRs open |
| 01 | Foundations and L0 | done (PR #12) |
| 02 | Search | done (PR #13); real-model runs open |
| 03 | People and corrections | done (PR #14); real-face runs open |
| 04 | Documents and sensitive tier | done (PR #15); real-card runs open |
| 05 | Places and episodes | done (PR #16); real-gallery runs open |
| 06 | Facts, provenance, consolidation, deletion | built (6.1 to 6.13, uncommitted); report `docs/eval-reports/06-facts-provenance-deletion.md` |
| 07 | Query pipeline | not started |
| 08 | Interfaces | not started |
| 09 | Evaluation release | not started |
| 10 | Optional LLM layer | not started |
| 11 | Android spike | not started |

## Session log (newest first, max 10)
- 2026-12-13: phase 06 built (6.1 to 6.13) in worktree `D:\PixelPal\wt-phase06` on `phase/06-facts-provenance-deletion`, uncommitted by owner decision. Migrations 0022 to 0025 (0022 renumbered after a clash with phase 05). Sub-agents built 6.2, 6.5, 6.6; opencode built 6.9. New: derivations and lineage, facts store, fact corrections, `pp explain`, `pp facts`, `pp forget`, tombstones in `db/tombstones.py`, audit event `forget`, `pp doctor` provenance check. ADR 0019. Synthetic gallery: precision and recall 1.000 on 3 seeds (injected places; real results `not measured`). Mistakes: a sub-agent venv is shared by all worktrees (`uv run` repoints it); a test could not fail first when code and test were written together (mutation checks used instead). Wave B defaults were decided by the agent (owner said do not stop): closure deletes dependent facts; see spec 06.
- 2026-12-13: grill on phase 06; spec 06 written (13 tickets, two waves). Built 6.1 (derivations, lineage), 6.2 (explain, sub-agent), 6.3 (facts store). Migrations 0022 (derivations, lineage; renumbered after a clash with phase 05) and 0023 (facts); 0024 reserved. Owner: the agent writes tests and code for all tickets; bulk commit at phase end.
- 2026-12-13: phase 05 built by sub-agents (all tickets mode AI by owner decision). Migrations 0016 to 0021 (0022 unused). New dependency `scipy`. Boundary F1 0.909 and place top-1 1.000 on the synthetic gallery (`docs/eval-reports/05-places-episodes.md`); real results `not measured`. Code review found and fixed a layer breach (`memory/` imported `ingest/`), a locality merge that undid the GPS split, test names, and a loader in `perception/`. Mistake: a merge was committed before its tests ran (fixed in `4381dc3`).
- 2026-12-13: phase 04 built by sub-agents (4.1 to 4.5, migrations 0012 to 0015). UIDAI reading added to ADR 0017. Owner decisions open: `other`-type photos are blurred but cannot be revealed; passport and licence patterns mask all OCR text. Disk: C: nearly full; user variables point temp, uv cache, venv and `PP_DB_PATH` to D:.
- 2026-12-13: grill on phase 05. Two waves; local-only place lookup; GPS and camera columns; home is a confirmed proposal; work dropped; trips need confirmed home; phase 06 owns facts. ADR 0018 and spec 05 written.
- 2026-12-13: ticket 2.3 (sub-agent): `perception/ocr.py` (gate, fake and RapidOCR engines), `OcrStage`, HMAC key helper, masking fix for a valid window inside a run of 13+ digits, DB-wide sweep test. Extra `ocr` added. Not wired: scanner does not enqueue `ocr` jobs and `pp index` does not run it yet (merge task).
- 2026-12-13: phase 01 closed (PR #12 merged). Grill on phase 02: masked storage now, one-pass OCR gate, equal-weight RRF, waves A and B, sub-agents only for `AI` tickets, migrations 0004 to 0006 reserved. Spec updated.
- 2026-12-13: phase 00 closed on the code side. PR #3 (specs sync) and PR #4 (spikes S1–S6) merged. S3 tool built (real run waits for the owner). Mistake: S1 overwrote `.gitattributes`; restored, and rule 13 added to CLAUDE.md.
- 2026-12-13: phase 00, tasks 0.4, 0.5, 0.6 in mode AI. OCR: RapidOCR and PaddleOCR mobile read all fields on 20 fake cards; RapidOCR faster; Hindi needs a Devanagari model. dateparser alone passes 12 of 24 phrases (gives days, not ranges). Launcher: hotkey Ctrl+Alt+Space is taken here; tkinter 145 ms start, pywebview 3.2 s start.
- 2026-12-13: phase 00, task 0.2 (S2). bf16 budget 280 runs at 2.7 img/s and fits 4 GB; budget 1120 does not. Benchmark grid cut after memory spill filled the page file on C:. Model data and venv live on D: (`D:\pixelpal-cache`).
- 2026-12-12: phase 00, task 0.1 (S1). 4 tests red to green. Option A (SQLCipher + sqlite-vec) works on Windows; WAL held no plaintext canary. Specs 01–03, glossary, and CLAUDE.md synced with ADRs.
- 2026-12-12: grill session 8 (eval). ADR 0016. Layers tested apart with injected observations. Own metric code. CI tiers set. Spike S6 added, CLAUDE.md edited for the Telegram/MCP removal.
- 2026-12-12: grill session 7 (interfaces). ADR 0015. Telegram and MCP dropped. Floating launcher added. Mac and iOS deferred.
