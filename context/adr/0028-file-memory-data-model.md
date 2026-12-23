---
status: accepted
---
# File memory data model and fact types

**Decision (owner, 2026-12-24).** The memory stays one encrypted SQLite file (ADR 0005, 0012). The graph stays plain SQL tables, no graph server. The layers are:
- **L0 observations:** one row per file version: file id, content hash, path, size, `modified_at_utc`, parser id, status (`present`, `missing`, `needs_ocr`, `skipped`, `unreadable`).
- **Chunks:** redacted text (ADR 0029) with heading path and parent chunk id; vectors in `sqlite-vec`; keywords in FTS5.
- **Entities:** `person`, `org`, `project`. Resolved by exact alias, then rule, then embedding, then the owner. Merges are reversible.
- **Facts:** five predicates only in release 1: `mentions` (file to entity), `version_of`, `duplicate_of`, `dated` (document date from content or metadata), `work_session` (files touched together in time). Every fact keeps `valid_from`, `recorded_at`, trust tier, derivation, and a source span (file id plus page, line or heading).

**Why.** Each predicate comes from a rule that has a clear test and a gate. There are no free-form facts, so nothing can be invented. The two-timeline fact, provenance and `explain` of ADR 0013 and 0019 carry over unchanged.

**Considered.** A graph database (Kuzu was archived in October 2025; a server breaks the single-file forget sweep). Community summaries (LLM cost at index time).

**Consequences.** Extraction order: metadata and regex first, GLiNER second, nothing else. An LLM proposal (later) enters at tier `llm_generated` and never feeds an extractor. The predicate registry (ADR 0019) is reused; photo predicates are removed.
