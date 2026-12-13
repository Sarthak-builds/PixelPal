# PixelPal — Project Overview

Status of choices: all choices below are **proposed from the research report**. The grill sessions confirm or change them. Decisions go to `adr/`.

## Summary
PixelPal is a local, Windows-first memory for a personal photo gallery. It turns photos into typed, versioned data in one encrypted SQLite file. It answers "who / when / where / which document" questions with sources. It uses no cloud service and no LLM in the default path.

The project also exists so the owner learns the ideas behind it by building them.

## Problem
Gallery search finds photos by look. It cannot answer "who was I with on Monday at the cafe", "how many times did I go to the gym in November", or "bring me my Aadhaar card". These questions need people, places, episodes, and time. Plain vector search fails on count and when-last questions.

## Target user
One person with 10k–100k photos on a Windows laptop. The photos come from a phone, WhatsApp, and screenshots. The user cares about privacy and about ID documents in the gallery.

## Goals
1. Answer who-with, when-last, count, where-was-I, timeline, and document questions from SQL over episodes, with a source photo for every answer.
2. Keep everything in one encrypted file. Make deletion verifiable.
3. Make every derived row replayable from raw observations plus user corrections.
4. Prove with measured results that SQL over episodes beats plain vector retrieval on aggregate and when-last questions.
5. Teach the owner the core ideas: bi-temporal facts, incremental clustering, episode segmentation, provenance.

## Success criteria
Targets come from the research report. **Values are filled in only from real runs.** Until then each value is `not measured`.

| Metric | Target | Measured |
|---|---|---|
| Face merge rate (two identities in one person) | < 1% of persons | not measured |
| Episode boundary F1 at ±15 min (synthetic) | ≥ 0.85 | 0.909 synthetic ([05](eval-reports/05-places-episodes.md)) |
| Document-type F1 (specimen set) | ≥ 0.95 | 1.000 synthetic, fake OCR engine ([04](eval-reports/phase-04-documents.md)); real cards not measured |
| Unmasked ID numbers in the database | 0 | 0 synthetic ([09](eval-reports/09-evaluation.md)) |
| Provenance coverage of answers | 100% | 100% on 22 traced synthetic answers ([09](eval-reports/09-evaluation.md)) |
| Hard-forget residues after sweep | 0 | 0 synthetic ([09](eval-reports/09-evaluation.md)) |
| Structured query latency p95, warm | < 500 ms | 5.84 ms with a fake embedder, model time not included ([07](eval-reports/07-query-pipeline.md)) |
| Vector search p95 on 100k rows | < 150 ms | not measured |
| Junk rate of stored facts | < 2% | 0.000 synthetic, tier-2 gate ([09](eval-reports/09-evaluation.md)) |
| who_with Jaccard (synthetic QA) | ≥ 0.8 | 0.973, arm A5, test split ([09](eval-reports/09-evaluation.md)) |

## Core user flows
1. **Index:** the user points PixelPal at photo folders. It scans, hashes, and runs the perception stages. It resumes after a crash.
2. **Ask:** the user types a question. PixelPal returns a templated answer, removable parse chips, and the source photos.
3. **Correct:** the user names a person, merges two people, or says "not this person". The correction survives every re-run.
4. **Fetch a document:** the user asks for an ID. PixelPal returns masked text and a blurred thumbnail. A PIN reveals the image.
5. **Forget:** the user deletes a photo, a person, or a document. PixelPal removes all derived data and proves it.
6. **Review:** PixelPal shows low-confidence items as yes/no cards.

## Phases
| Phase | Name | Spec |
|---|---|---|
| 00 | Spikes and ADRs | [00-spikes](feature-specs/00-spikes.md) |
| 01 | Foundations and L0 | [01-foundations](feature-specs/01-foundations.md) |
| 02 | Search | [02-search](feature-specs/02-search.md) |
| 03 | People and corrections | [03-people-corrections](feature-specs/03-people-corrections.md) |
| 04 | Documents and sensitive tier | [04-documents](feature-specs/04-documents.md) |
| 05 | Places and episodes | [05-places-episodes](feature-specs/05-places-episodes.md) |
| 06 | Facts, provenance, consolidation, deletion | [06-facts-provenance-deletion](feature-specs/06-facts-provenance-deletion.md) |
| 07 | Query pipeline | [07-query-pipeline](feature-specs/07-query-pipeline.md) |
| 08 | Interfaces (web UI, floating launcher) | `context/feature-specs/08-interfaces.md` |
| 09 | Evaluation release | [09-evaluation-release](feature-specs/09-evaluation-release.md) |
| 10 | Optional LLM layer | not written yet |
| 11 | Android spike | not written yet |

Build order: **layer phases**, in the order above (learning project). Phases 10 and 11 are after the MVP.

## Feature index
| Priority | Feature | Phase |
|---|---|---|
| P0 | Five spikes with measured numbers | 00 |
| P0 | Encrypted single-file DB, job table, scanner, EXIF time | 01 |
| P0 | Embeddings, gated OCR with ID masking, hybrid search | 02 |
| P0 | Face people, corrections, review queue | 03 |
| P0 | Episodes, places, facts, provenance, hard forget | 05–06 |
| P0 | Query pipeline with fixed SQL per intent | 07 |
| P0 | Graph search in SQLite (neighbourhood expansion, hybrid retrieval, fact search) | 07 |
| P1 | Graph explore view in the UI | 08 |
| P0 | Synthetic gallery with exact ground truth | 01–09 |
| P1 | Document detection, HMAC dedup, PIN reveal | 04 |
| P1 | Local web UI (FastAPI + HTMX) | 08 |
| P1 | Floating launcher (global hotkey search box) | 08 |
| P1 | Evaluation arms A0–A5, private real set | 09 |
| P2 | LLM planner, optional captions | 10 |
| P2 | Android port | 11 |

## Tech (one line per layer; details in architecture.md §1)
- Language and tools: Python 3.12, uv, ruff, pytest.
- Storage: SQLite file with SQLCipher, sqlite-vec, FTS5.
- Perception: EmbeddingGemma 2, YuNet + SFace, PaddleOCR (RapidOCR fallback).
- Memory builder: plain Python and SQL.
- Query: rules, embedding intent classifier, fixed SQL per intent, templates.
- Interfaces: FastAPI + Jinja2 + HTMX; floating launcher on a global hotkey (ADR 0015).

## Scope
In: everything in phases 00–09.
Out until phases 10–11: LLM planner, captions, Android.

## Non-goals
- No cloud service in the default path.
- No LLM in the default path. An LLM never writes memory or SQL.
- No multi-user support.
- No iOS.
- No video or audio.
- No photo editing.
- No Android code before phase 11.
- No Telegram bot and no MCP server (ADR 0015).
- No Windows Search or Spotlight plug-in in the MVP. No Mac support before a post-MVP phase.
