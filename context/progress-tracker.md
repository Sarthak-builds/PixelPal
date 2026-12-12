# Progress Tracker

updated: 2026-12-11
phase: setup (before phase 00)
spec: none active
task: grill sessions 1–8 (setup, storage, perception, ingestion, memory builder, query, interfaces, eval) done; ADRs 0001–0016 written
branch: chore/grill-session-1 (local, not pushed)
status: ADR 0016 not yet committed (waiting for owner approval)

## Next
1. Commit ADR 0016 and this tracker. Push and PR only when the owner says so.
2. Grill sessions: Android (phase 11, short). Phase 04 grill: documents (Aadhaar legal check). Phase 05 grill: places, home/work, trips.
3. `architecture.md` drift pass is done (all sections match ADRs 0004–0016). Not yet committed.
4. Update `context/feature-specs/01-foundations.md` (and 02, 03) to match the ADRs before phase 01 starts.
5. `/teach` workspace is in `docs/learning/` (lesson 1 done by the owner later). Teach the memory layer before building phases 03 to 06.
6. Add terms to `context/glossary.md`: rebuild, derived data, tombstone, `time_source`, launcher.
3. Phase 04 grill: document detection. Phase 05 grill: places.
3. Confirm the 80% coverage gate in phase 01.
4. Phase 04 grill: read UIDAI Aadhaar Data Vault FAQ v10; may change ADR 0001.
5. Read `docs/research/competitors-and-improvements.md` per layer in each grill.

## Blockers
- ADRs 0001–0006 exist. Perception and later layers are still proposed.
- Spike S1 (sqlite-vec inside SQLCipher) is unverified. It gates ADR 0005.
- Spikes S2 (EmbeddingGemma 2 on 4 GB VRAM), S3 (SFace threshold) and S4 (OCR on ID cards) are unverified. They gate ADR 0009. Spike S6 (launcher) gates ADR 0015.
- Framework choices are open (including LangChain and LangGraph). They are decided layer by layer.

## Phase status
| Phase | Name | Status |
|---|---|---|
| 00 | Spikes and ADRs | not started |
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
