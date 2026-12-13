# Progress Tracker

updated: 2026-12-13
phase: 03 People and corrections (built; review fixes running)
spec: context/feature-specs/03-people-corrections.md
task: phase 02 is merged (PR #13). Phase 03 tickets 3.1 to 3.6 are built and merged on `phase/03-people-corrections` (sub-agents, modes switched to AI by the owner). 261 unit tests pass, coverage 94%. A review-fix agent is running. Not pushed.
branch: phase/03-people-corrections (from `main`)
status: phase 03 code built; fixes from code review pending merge; Done list open (CI on a PR; real-face numbers `not measured`).

## Next
1. **Owner, phase 03:** approve push and PR for `phase/03-people-corrections`. On your machine: `uv sync --extra faces`, run the face integration test, then S3 (see `spikes/s3_results.md`) and the local merge-rate check on your labelled faces. Phase 02 items still open: real-model runs (`--extra embed --extra ocr`), the spaced-run masking decision, the stale text vector decision. C: has under 1 GB free: free space (page file, Recycle Bin); venvs for agents live on D:.
2. **Owner, S3 (SFace threshold):** the tool is built (`spikes/s3_*.py`, 10 tests pass on synthetic data). Run the 3 steps in `spikes/s3_results.md`: extract, label about 200 faces into folders, sweep. Paste the `S3` lines back. Real faces stay on the owner's machine; the agent never reads them.
3. **Owner, S5:** review the 24 expected answers in `spikes/test_s5_dates.py` (they are the agent's defaults for product decisions such as "last week = Monday to Sunday").
4. **Owner, task 0.7:** finalise the ADRs from the drafts at the end of `spikes/s1_results.md` to `s6_results.md`. Main points: S4 adds Hindi (a Devanagari model is needed) and is weak evidence on engine order, so ADR 0009's order stays until a real-card test; S6 prefers `pywebview` only because it can show our HTML (new dependency); S5 keeps own-rules-first and needs `languages=["en","hi"]`; S2 limits the vision budget to 280.
5. Later grills: phase 04 (documents; read UIDAI Aadhaar Data Vault FAQ v10; may change ADR 0001), phase 05 (places, home/work, trips), phase 11 (Android).
6. `/teach` workspace is in `docs/learning/`. Lesson 1 waits for the owner. Teach the memory layer before phases 03 to 06.
7. Phase 01: 10 tickets are published in `context/feature-specs/01-foundations.md` (owner approved the breakdown on 2026-12-13). Start with 1.1 (repo, config, CI): the agent plans it and waits for approval. Tickets 1.1 and 1.2 run interactively. Standing approval for the trial: after 1.2, tickets 1.3, 1.4, 1.9 may run as sub-agents via `/implement-spec`; sub-agents may commit on worktree branches and merge into `phase/01-foundations`. Pushes, PRs, and `main` need the owner's yes each time. Tickets 1.5 and 1.10 are the owner's (`You-test`).

## Blockers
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
| 03 | People and corrections | built on `phase/03-people-corrections`; PR open items |
| 04 | Documents and sensitive tier | not started |
| 05 | Places and episodes | not started |
| 06 | Facts, provenance, consolidation, deletion | not started |
| 07 | Query pipeline | not started |
| 08 | Interfaces | not started |
| 09 | Evaluation release | not started |
| 10 | Optional LLM layer | not started |
| 11 | Android spike | not started |

## Session log (newest first, max 10)
- 2026-12-13: ticket 2.3 (sub-agent): `perception/ocr.py` (gate, fake and RapidOCR engines), `OcrStage`, HMAC key helper, masking fix for a valid window inside a run of 13+ digits, DB-wide sweep test. Extra `ocr` added. Not wired: scanner does not enqueue `ocr` jobs and `pp index` does not run it yet (merge task).
- 2026-12-13: phase 01 closed (PR #12 merged). Grill on phase 02: masked storage now, one-pass OCR gate, equal-weight RRF, waves A and B, sub-agents only for `AI` tickets, migrations 0004 to 0006 reserved. Spec updated.
- 2026-12-13: phase 00 closed on the code side. PR #3 (specs sync) and PR #4 (spikes S1–S6) merged. S3 tool built (real run waits for the owner). Mistake: S1 overwrote `.gitattributes`; restored, and rule 13 added to CLAUDE.md.
- 2026-12-13: phase 00, tasks 0.4, 0.5, 0.6 in mode AI. OCR: RapidOCR and PaddleOCR mobile read all fields on 20 fake cards; RapidOCR faster; Hindi needs a Devanagari model. dateparser alone passes 12 of 24 phrases (gives days, not ranges). Launcher: hotkey Ctrl+Alt+Space is taken here; tkinter 145 ms start, pywebview 3.2 s start.
- 2026-12-13: phase 00, task 0.2 (S2). bf16 budget 280 runs at 2.7 img/s and fits 4 GB; budget 1120 does not. Benchmark grid cut after memory spill filled the page file on C:. Model data and venv live on D: (`D:\pixelpal-cache`).
- 2026-12-12: phase 00, task 0.1 (S1). 4 tests red to green. Option A (SQLCipher + sqlite-vec) works on Windows; WAL held no plaintext canary. Specs 01–03, glossary, and CLAUDE.md synced with ADRs.
- 2026-12-12: grill session 8 (eval). ADR 0016. Layers tested apart with injected observations. Own metric code. CI tiers set. Spike S6 added, CLAUDE.md edited for the Telegram/MCP removal.
- 2026-12-12: grill session 7 (interfaces). ADR 0015. Telegram and MCP dropped. Floating launcher added. Mac and iOS deferred.
- 2026-12-12: grill session 6 (query). ADR 0014. Added `about_entity` intent and fact-search fallback. Approved `dateparser` and `RapidFuzz`. Dropped OpenTelemetry/Phoenix and `learned_prefs`.
- 2026-12-12: grill session 5b (facts, corrections, deletion, provenance). ADR 0013. Dropped `routine`, decay mode, profile and procedural tables from the MVP.
- 2026-12-12: grill session 5a (faces, episodes). ADR 0011. Graph search added to scope: graph stays in SQLite, no graph database (ADR 0012).
- 2026-12-12: grill session 4 (ingestion). No watcher, read-only sources, job rules, one-worker loop. ADR 0010.
- 2026-12-12: grill session 3 (perception). Pure-function contract, hardware rules, time source, model plan. ADRs 0007–0009. ADR 0006 time paragraph changed.
- 2026-12-12: grill session 2 (storage). No ORM. Plan A encryption with plan C fallback. ADRs 0004–0006 written. Competitor research file added.
- 2026-12-11: grill session 1. Goals, metrics, non-goals, learning modes, security, tests, naming, git/CI confirmed. ADRs 0001–0003 written.
- 2026-12-10: setup session. Research report read. Stack proposed and accepted as a starting point. Skills vendored. Hooks written and tested (33 cases). Context files written. Grill deferred to the next session.
