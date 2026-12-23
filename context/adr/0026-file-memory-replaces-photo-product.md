---
status: accepted
---
# The file memory replaces the photo product

**Decision (owner, 2026-12-24).** The project becomes a local, Windows-first memory for files: docx, pdf, xlsx, pptx, md, txt, code and other text files. It replaces the people-core photo product of ADR 0025. Photos and images come back after the file pipeline works (phase 24, a plugin source). The working name stays "PixelPal" until the owner picks a new name, before the first public release.

**Why.** The owner wants an AI-engineering project that memory-layer companies can read, run and judge. The research (`research_notes/Local file memory graph strategy/`) found that the memory companies have graphs, vector indexes and versioning, but offer no checked deletion, no typed file facts and no safe clean-up. PixelPal already has the hard parts: an encrypted single file, typed versioned facts, provenance, hard forget with a physical sweep, undo, and eval gates.

**Rules for the cut.**
- Tag first: `archive/photo-people-core-v1`. Restore: `git switch -c restore-photos archive/photo-people-core-v1`. Nothing is lost.
- Applied migrations are never edited. A new migration drops the photo tables.
- The new product uses a new default database file and a new keyring entry. The owner's real photo database and its key are never opened by the new code. The owner keeps the backup.
- Kept: encrypted DB and migrations, job table, keyring and token security, facts, provenance, corrections, undo, forget, audit log, eval harness, launcher, CLI, API shell.
- Removed from the main line: faces, people, places, episodes, camera data, photo ingest, photo query intents, the photo wizard.
- The documents code of the archive tag (ID-card masking, OCR) is not restored. It was built for ID cards and gave false matches on real data (ADR 0025).
- The landing site and waitlist get a "moved" notice. The owner decides the text.

**Consequences.** ADR 0025 is superseded for the main line. ADR 0014 (query pipeline) stays superseded. ADR 0011, 0018 (people, episodes, places) become history.
