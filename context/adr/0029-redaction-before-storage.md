---
status: accepted
---
# Redact secrets and ID numbers before text is stored

**Decision (owner, 2026-12-24).** The index stores the text of every chunk, so it must never hold a raw secret or ID number (CLAUDE.md §9 stays). The parse stage applies two filters before chunking:
1. **Skip list.** These files are never read: `.env*`, `*.pem`, `*.key`, `*.pfx`, `*.kdbx`, `id_rsa*`, browser and password-manager exports, and files whose names match a secret pattern. Status is `skipped`, with a reason code.
2. **Redaction.** Patterns replace a match with `[REDACTED:<kind>]` before any write: private-key blocks, cloud and API key shapes, `password`/`secret`/`token` assignments, payment card numbers (Luhn), and national ID numbers (checksum plus a context word, ADR 0017 lesson: a checksum alone gave 34 false cards).

Only redacted text reaches the database, FTS5, vectors, logs and `explain` output. The file on disk is never changed.

**Why.** An encrypted DB still leaks if it is opened. Redaction at the stage boundary is one place, easy to test with a DB-wide sweep (the existing canary approach) and a golden table. A false redaction is the safe error. A missed secret is the real risk.

**Consequences.**
- The owner cannot search for a redacted value itself. The source file is still on disk.
- Patterns are data in config, not model output. An LLM never decides what to redact.
- Not measured: miss rate on real files. Golden tests cover the listed patterns only. A DB-wide sweep runs in CI on the synthetic computer.
