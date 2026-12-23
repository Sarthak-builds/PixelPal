# PixelPal — Project Overview

Status of choices: ADRs 0026 to 0032 (2026-12-24) set the file-memory direction. A choice with no ADR is still **proposed**. Photo-era choices (ADR 0001 to 0025) stay valid only where a file-memory ADR keeps them.

## Summary
PixelPal is becoming a local, Windows-first, English-only memory for files: docx, pdf, xlsx, pptx, md, txt, code and other text files (ADR 0026, 0027). It turns files into typed, versioned facts in one encrypted SQLite file. It answers "which file, who, when, which version" questions with the source file and place for every answer. Later it also organises files and shows drive usage, with undo. It uses no cloud service and no LLM in release 1.

The project is an AI-engineering project. Memory-layer companies are the audience, so a public eval and an open interface (a read-only MCP server, later an SDK and a LangGraph store) matter as much as the app. The owner also learns the ideas by building them.

## Problem
Windows search finds file names and, on some PCs, plain meaning. It cannot say which file is the latest version of a résumé, who a contract names, or what the owner worked on last week. "Chat with your files" tools give answers with no proof, upload files to the cloud, or disappear (Rewind, Hyperlink). Memory companies sell agent memory as a cloud API. None of the tools surveyed combines local-only storage, cited answers, version links, checked deletion and undoable clean-up. This is inference from the research (`research_notes/Local file memory graph strategy/`), with no demand data.

## Target user
Main audience: AI engineers and memory startups who read, run and judge the code. End user: one person with 10k–200k files on a Windows laptop (C: and D:) who cares about privacy.

## Goals
1. Find a file by meaning, name, entity, time or version, with a source span for every answer.
2. Keep everything in one encrypted file. Make deletion verifiable (physical sweep, canary).
3. Make every derived row replayable from observations plus user corrections.
4. Prove with a public eval, with a grep-agent baseline and published failures, what typed facts add over plain search.
5. Offer safe clean-up: group, dedupe, quarantine, undo. Never delete.
6. Teach the owner the core ideas: hybrid retrieval, bi-temporal facts, provenance, safe agent actions.

## Success criteria
Targets are proposed in the research and the grill. **Values are filled in only from real runs.** Until then each value is `not measured`.

| Metric | Target | Measured |
|---|---|---|
| Retrieval nDCG@10 and Recall@10 vs grep baseline (synthetic computer) | beat the baseline, with intervals | not measured |
| Provenance coverage of answers | 100% | not measured |
| Hard-forget residues after sweep (text, vectors, FTS, WAL) | 0 | not measured |
| Redaction sweep: raw secrets or ID numbers found in the DB | 0 | not measured |
| Version-chain precision (synthetic) | ≥ 0.9 | not measured |
| Organiser undo restores every moved file | 100% | not measured |
| Query latency p95, warm, model time included | < 500 ms | not measured |
| Model download (embedder, int8) | ≤ 350 MB | about 150 MB, ADR 0031 (file size, not installed size) |
| Indexing speed per 1,000 files, CPU | set after first run | not measured |

## Core user flows
1. **Index:** the user approves roots. It scans, hashes, parses, redacts, chunks, embeds and extracts facts. It resumes after a crash.
2. **Ask:** the user types a question or opens the hotkey box. PixelPal returns ranked files with cited passages. It never writes prose in release 1.
3. **Pick:** the hotkey box finds "resume", the user selects the file, and the file goes to the clipboard so Ctrl+V works in an upload window.
4. **Correct:** the user merges two entities or unlinks a wrong version. The correction survives every re-run.
5. **Forget:** the user deletes a file from memory. PixelPal removes all derived data and proves it. The file on disk is not touched.
6. **Organise (release 2):** PixelPal proposes a plan, shows a dry-run, the user approves, files move to quarantine, and one command undoes it.

## Phases
**File memory (current, ADR 0026).** Specs for phases 18 to 24 are written when each phase starts.
| Phase | Name | Spec |
|---|---|---|
| 16 | Cut and replace (archive tag, remove photo code, new defaults) | [16-file-memory-cut](feature-specs/16-file-memory-cut.md) |
| 17 | Scan, parse, redact, store; synthetic computer v0 | [17-scan-parse-store](feature-specs/17-scan-parse-store.md) |
| 18 | Chunk, embed, hybrid search, `explain` (ADR 0031) | not written yet |
| 19 | Facts: entities, versions, duplicates, work sessions | not written yet |
| 20 | Forget, correct, undo, eval harness and gates | not written yet |
| 21 | Hotkey launcher, web UI, read-only MCP server (release 1) | not written yet |
| 22 | Organiser and drive view (release 2) | not written yet |
| 23 | Python SDK and LangGraph store (release 2) | not written yet |
| 24 | Images and photos as a plugin source | not written yet |

**Photo era (history, ADR 0025 and 0026).**
| Phase | Name | Spec |
|---|---|---|
| 00 | Spikes and ADRs | [00-spikes](feature-specs/00-spikes.md) |
| 01 | Foundations and L0 | [01-foundations](feature-specs/01-foundations.md) |
| 02 | Search | [02-search](feature-specs/02-search.md) |
| 03 | People and corrections | [03-people-corrections](feature-specs/03-people-corrections.md) |
| 04 | Documents and sensitive tier (archived, ADR 0025) | [04-documents](feature-specs/04-documents.md) |
| 05 | Places and episodes | [05-places-episodes](feature-specs/05-places-episodes.md) |
| 06 | Facts, provenance, consolidation, deletion | [06-facts-provenance-deletion](feature-specs/06-facts-provenance-deletion.md) |
| 07 | Query pipeline | [07-query-pipeline](feature-specs/07-query-pipeline.md) |
| 08 | Interfaces (web UI, floating launcher) | `context/feature-specs/08-interfaces.md` |
| 09 | Evaluation release | [09-evaluation-release](feature-specs/09-evaluation-release.md) |
| 10 | Optional LLM layer | not written yet |
| 11 | Android spike | not written yet |

Build order: **layer phases**, in the order above (learning project). Photo phases 10 (captions, parked) and 11 (Android) are not part of the file memory.

## Feature index (file memory)
| Priority | Feature | Phase |
|---|---|---|
| P0 | Archive tag, photo code removed, new DB defaults | 16 |
| P0 | Roots, excludes, file id and hash scanner, parsers, redaction, jobs | 17 |
| P0 | Synthetic computer with exact ground truth | 17–20 |
| P0 | Chunking, hybrid search (FTS5 + vectors + RRF), cited answers, `explain` | 18 |
| P0 | Facts: `mentions`, `version_of`, `duplicate_of`, `dated`, `work_session` | 19 |
| P0 | Hard forget with sweep, corrections, undo, eval gates, grep baseline | 20 |
| P1 | Hotkey launcher with file to clipboard, web UI | 21 |
| P1 | Read-only MCP server | 21 |
| P1 | Organiser (type and topic), quarantine, undo journal; drive view | 22 |
| P2 | Python SDK, LangGraph `BaseStore` adapter | 23 |
| P2 | Optional packs: OCR for scanned PDFs, reranker, local LLM proposer | after 20, each needs an ADR |
| P2 | Images and photos | 24 |

## Tech (one line per layer; details in architecture.md §0)
- Language and tools: Python 3.12, uv, ruff, pytest.
- Storage: SQLite file with SQLCipher, sqlite-vec (int8, brute force), FTS5. Graph as SQL tables (ADR 0012, 0028).
- Parse: MarkItDown, `pypdfium2` text-layer check, tree-sitter for code. Docling and OCR are optional packs.
- Embeddings: `gte-modernbert-base` int8 ONNX on CPU (ADR 0031).
- Facts: metadata, regex, GLiNER small (ONNX). No LLM in release 1.
- Query: rule router, FTS5 + vector with RRF, optional reranker, cited answers.
- Interfaces: CLI, FastAPI + Jinja2 + HTMX, hotkey launcher, read-only MCP server (ADR 0030).

## Scope
In: phases 16–21 (release 1), then 22–23 (release 2).
Out until a later ADR: local LLM, OCR pack, reranker pack, images and photos (phase 24).

## Non-goals
- No cloud service, no cloud LLM, no egress (ADR 0027).
- No non-English text.
- No LLM in release 1. An LLM never writes memory or SQL.
- No multi-user support.
- No video or audio.
- No file editing, and never a delete. The organiser moves to quarantine only (ADR 0030).
- No MCP tool that moves, forgets or corrects (ADR 0030).
- No Telegram bot, no iOS, no Android before a new ADR.
- No Windows Search or Spotlight plug-in. No Mac support before a later phase.
