---
status: accepted
---
# Memory builder: facts, corrections, deletion, provenance

**Predicates (MVP).** Registry: `companion_of`, `visits`, `home_area`, `work_place`, `holds_aadhaar/pan/passport/dl` (phase 04), `lives_in`, `relation_to_self`. `routine` is dropped: no MVP question needs it. Each predicate has a fixed cardinality and a gate. No LLM judges a fact.

**Bi-temporal facts.** Two timelines: `valid_from`/`valid_to` (world) and `recorded_at`/`expired_at` (record). A new value for a `one` predicate closes the old fact (`valid_to`, `expired_at`, `superseded_by`); it never edits it. The only in-place change is `upsert_fact`, which raises `support_count` and extends `valid_to` for a live row with the same key. `fact_key` is a truncated SHA-256 over subject, predicate, object, and day bucket. Mode: `You-test`.

**Time travel.** Both timelines are stored. Queries and the UI show "current" only. An "as known at" read exists in the Python API and `pp explain`, for tests and learning.

**Quality gate.** Before commit: predicate in registry, both entities exist, support met, confidence ≥ 0.5. Extractors read only trust tiers `user`, `deterministic`, `model` (the firewall).

**Corrections.** `corrections` is append-only. Corrections point to stable L0 keys: a face is `(content_hash, face_index)`, a photo is `content_hash`. Persons the owner creates or renames are L1 rows with trust tier `user`; a rebuild never drops them. Undo is a new correction row. Replay runs in id order. A rejected fact key is blocked from re-derivation.

**Deletion modes.** Two: **retract** (close the fact in time, history stays) and **hard forget** (ADR 0005, `architecture.md` §7.8) on a photo, a person, or a document. "Decay" is dropped from the MVP.

**Tombstones.** Hard forget writes keyed-HMAC tombstones, never raw hashes. A forgotten photo gets one tombstone that blocks re-ingest. Forgetting a person deletes their face rows, vectors, and exemplars and keeps the photos; it adds a tombstone `(content_hash, 'faces')` per photo, so the face stage skips them. The `deletions` row holds only HMACs and a time.

**Backups.** `pp backup` keeps the last 3 snapshots. After a hard forget, PixelPal prints a warning that lists the older backups that still hold the data.

**Provenance.** `lineage` rows exist only for L1–L4 outputs. L0 rows carry `(content_hash, stage, model_id)` and a `derivation_id`. `explain(kind, id)` walks lineage down to photo hashes. Every answer stores a `provenance_id`. Coverage must be 100%.

**Profile and procedural memory.** `profile_facts`, `user_rules`, and `learned_prefs` are removed from the MVP. "Profile" is a SQL view over confirmed facts (home, work, self). Rules and learned preferences go to phase 10. The `sessions` table is decided in the query grill.

**Fact search.** Each fact gets a short template text with masked values only (no LLM text), embedded into `vec_txt_fact`. The table is rebuilt when facts are rebuilt. This is the "fact search" of ADR 0012.

**Amended by ADR 0019.** `fact_evidence` and the `predicates` table are dropped (lineage and a code registry replace them), `vec_txt_fact` moves to phase 07, and `support_count` is the recomputed total.
