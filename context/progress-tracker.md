# Progress Tracker

updated: 2026-12-10
phase: setup (before phase 00)
spec: none active
task: scaffolding of context, skills, hooks, git
branch: chore/context-setup
status: PR open (chore/context-setup)

## Next
1. Merge `chore/context-setup`. Restart the session so skills load.
2. Grill session 1: confirm goals, naming, security rules, git workflow. Write first ADRs.
3. Grill sessions per layer: storage → perception → ingestion → memory builder → query → interfaces → eval → Android.

## Blockers
- No ADR exists yet. All architecture choices are proposed.
- Open Round 1 answers (accepted as defaults, to confirm in the grill): goals, success metrics, non-goals, learning modes, security boundaries, test strategy, `pixelpal`/`pp` naming, git and CI.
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
- 2026-12-10: setup session. Research report read. Stack proposed and accepted as a starting point. Skills vendored. Hooks written and tested (33 cases). Context files written. Grill deferred to the next session.
