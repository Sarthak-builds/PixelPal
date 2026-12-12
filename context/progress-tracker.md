# Progress Tracker

updated: 2026-12-12
phase: 00 Spikes and ADRs (in progress)
spec: context/feature-specs/00-spikes.md
task: 0.1 spike S1 built (4 tests pass; results in `spikes/s1_results.md`). Option A passed.
branch: phase/00-spikes (local, not pushed; stacked on `chore/specs-and-glossary-sync`)
status: S1 work not yet committed (waiting for owner approval)

## Next
1. Commit S1 work. Push and PR only when the owner says so. Merge PR for `chore/specs-and-glossary-sync` first.
2. Task 0.2: spike S2 (EmbeddingGemma 2 throughput on the 4 GB GPU), after the owner approves.
3. Owner writes ADR 0017 (S1 result) in task 0.7, using the draft in `spikes/s1_results.md`.
4. Later grills: phase 04 (documents; read UIDAI Aadhaar Data Vault FAQ v10; may change ADR 0001), phase 05 (places, home/work, trips), phase 11 (Android).
5. `/teach` workspace is in `docs/learning/`. Lesson 1 waits for the owner. Teach the memory layer before phases 03 to 06.

## Blockers
- ADRs 0001–0016 are final. Spikes still gate some of them: S1 (done, option A passed) for ADR 0005; S2, S3, S4 for ADR 0009; S5 for ADR 0014 (dateparser); S6 for ADR 0015.
- Python 3.12 is installed through uv. The spike environment is in `spikes/` (`sqlcipher3-wheels` 0.5.7, `sqlite-vec` 0.1.9, `pytest`).

## Phase status
| Phase | Name | Status |
|---|---|---|
| 00 | Spikes and ADRs | in progress (S1 built) |
| 01 | Foundations and L0 | not started |
| 02 | Search | not started |
| 03 | People and corrections | not started |
| 04 | Documents and sensitive tier | not started |
| 05 | Places and episodes | not started |
| 06 | Facts, provenance, consolidation, deletion | not started |
| 07 | Query pipeline | not started |
| 08 | Interfaces | not started |
| 09 | Evaluation release | not started |
| 10 | Optional LLM layer | not started |
| 11 | Android spike | not started |

## Session log (newest first, max 10)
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
