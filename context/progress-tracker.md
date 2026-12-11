# Progress Tracker

updated: 2026-12-11
phase: setup (before phase 00)
spec: none active
task: grill session 1 done; ADRs 0001–0003 written
branch: main (new branch needed for the ADR commit)
status: ADRs not yet committed (waiting for owner approval)

## Next
1. Commit ADRs 0001–0003 and this tracker (owner approves files and message).
2. Grill sessions per layer: storage → perception → ingestion → memory builder → query → interfaces → eval → Android.
3. Confirm the 80% coverage gate in phase 01.

## Blockers
- Only ADRs 0001–0003 exist (security, git/CI, naming). All architecture choices are still proposed.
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
- 2026-12-11: grill session 1. Goals, metrics, non-goals, learning modes, security, tests, naming, git/CI confirmed. ADRs 0001–0003 written.
- 2026-12-10: setup session. Research report read. Stack proposed and accepted as a starting point. Skills vendored. Hooks written and tested (33 cases). Context files written. Grill deferred to the next session.
