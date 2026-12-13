# 04 — Documents and sensitive tier
- status: done on the code side (PR #15 merged 2026-12-13); owner's real-card runs open
- branch: phase/04-documents
- arch: architecture.md §6 (OCR, masking), §9 (security), §5 (L0, L1), ADR 0015 (PIN, audit)
- adr: 0001, 0017 (masked text, keyed HMAC), 0009 (OCR), 0015, 0016 (eval)

## Goal
Find ID documents in photos, keep one entity per document by keyed HMAC, put document photos in a sensitive tier (blurred thumbnail, PIN reveal, audit log), and give a CLI to list, show, and reveal documents.

## Concepts
- Keyed HMAC dedup of document numbers (ADR 0017; UIDAI ADV FAQ v10 Q23: a plain hash is not allowed as a reference key) → `memory/documents.py`
- Detection from text rules plus an image signal, no new model → `perception/id_docs.py`
- PIN hashing with `hashlib.scrypt` and a stored lockout (ADR 0015) → `security/pin.py`
- Append-only audit log → `memory/audit.py`

## Scope
In: `id_detections` (written by the OCR stage), `docs` stage, `doc_detections`, `documents`, sensitive flag, blurred thumbnail, `pp pin set`, `pp docs`, `pp doc show`, `pp doc reveal`, `audit_log` (reveals and failed PIN tries), SPECIMEN card generator, per-type F1.
Out: field extraction (name, date of birth, address), `find_document` intent (phase 07), HTTP reveal token (phase 08), forget rows in `audit_log` (phase 06), `vec_img_eg2_768_hi` (dropped for the MVP), voter ID and other types.
Grill decisions (2026-12-13): UIDAI rules are read as written for requesting entities, so personal use keeps ADR 0001 and 0017; note added to ADR 0017. Types: Aadhaar, PAN, passport, driving licence (regex; only Aadhaar has a checksum); the rest is `other`. A detection stores type, confidence, masked number, keyed HMAC. A document entity is `(doc_type, number_hmac)`. Detection = OCR text rules plus image-vector similarity to a text prototype. A document photo gets a blurred thumbnail; the sharp one is not kept; masked text stays searchable. Every reveal asks for the PIN (lock after 5 wrong tries for 15 minutes, growing delays, stored in the DB). Spaced-run masking and re-embed on text change are fixed in 4.1.

## Acceptance criteria
- Given OCR text with a valid number split by spaces inside a longer run, when stored, then it is masked.
- Given a changed `photo_text`, when `pp index` runs, then its text vector is rebuilt.
- Given a fake Aadhaar card, when the `docs` stage runs, then one `doc_detections` row and one `documents` entity exist, with no raw number in any table.
- Given front and back of one card (same number), when indexed, then one `documents` entity holds both photos.
- Given a DB-wide sweep after indexing SPECIMEN cards, when run, then zero unmasked valid numbers are found (all tables, shadow tables, `-wal`).
- Given a document photo, when its thumbnail is read, then it is the blurred one and no sharp thumbnail exists.
- Given a wrong PIN 5 times, when a 6th try comes, then it is refused until the lock ends, and every failed try is in `audit_log`.
- Given a correct PIN, when `pp doc reveal` runs, then the original opens, no path is printed, and a reveal row is in `audit_log`.
- Given synthetic cards, when per-type F1 runs with the real OCR engine, then the numbers are recorded; real-card results are `not measured` until the owner's local run.
- Given the `audit_log` table, when any update or delete is tried, then it is refused.

## Tasks (one task = one session)
Mode: AI = AI writes tests + code and explains · You-test = I write tests, AI writes code · You = I write both, AI hints + reviews
Order: wave A = 4.1, 4.3, 4.5 generator; wave B = 4.2; wave C = 4.4 and 4.5 metrics. All tickets are `AI`. Sub-agent rules as in phase 03 (worktree commits, merge into `phase/04-documents`; push, PR, new dependency need the owner's yes; stop after 2 failed attempts; no real documents; venvs and caches on D:).
Migrations: `0012` `id_detections` (4.1); `0013` `doc_detections`, `documents` (4.2); `0014` PIN and `audit_log` (4.3); `0015` sensitive flag (4.4).

### 4.1 Masking hardening and id_detections — AI
Tests (TDD order): 1. test_spaced_run_number_masked_when_split_by_spaces 2. test_id_detection_stored_without_raw_number 3. test_text_vector_rebuilt_when_text_changes
Build: `perception/id_docs.py`, `masking.py` fix, OcrStage writes `id_detections` (kind, masked number, HMAC), `embed_txt` job key carries a text hash.

### 4.2 `docs` stage and document entities — AI
Tests: 1. test_aadhaar_card_detected_when_keywords_and_number_present 2. test_front_and_back_share_one_entity 3. test_no_entity_when_no_number
Build: `perception/id_docs.py` (type rules), image prototype signal, `DocStage`, `memory/documents.py`.

### 4.3 PIN and audit log — AI
Tests: 1. test_pin_verifies_when_correct 2. test_lock_after_five_wrong_tries 3. test_failed_try_written_to_audit_log 4. test_audit_log_refuses_update_and_delete
Build: `security/pin.py`, `memory/audit.py`, `pp pin set`.

### 4.4 Sensitive tier and document CLI — AI
Tests: 1. test_document_photo_gets_blurred_thumbnail 2. test_thumb_stage_keeps_blur_when_rerun 3. test_reveal_needs_pin_and_prints_no_path 4. test_docs_lists_counts_only
Build: sensitive flag, blur in the thumbnail path, `pp docs`, `pp doc show`, `pp doc reveal`.

### 4.5 SPECIMEN cards and document metrics — AI
Tests: 1. test_generator_is_deterministic_when_seed_fixed 2. test_per_type_f1_is_one_for_perfect_detection 3. test_db_wide_sweep_finds_no_raw_number
Build: `eval/generator/cards.py` (Pillow, watermarked SPECIMEN), `eval/metrics/documents.py`, integration F1 run, report in `docs/eval-reports/`.

## Interfaces
`mask_ids(text, *, hmac_key) -> MaskedText`; `classify_document(masked_text, detections, image_signal, *, params) -> DocumentResult`; `verify_pin(conn, pin, now, *, params, hmac_key, route) -> PinResult`; `write_audit(conn, event, now, *, route, hmac_key, ...)`.

## Security notes
No raw number, name, date of birth, or address is stored. Logs and CLI output show masked values only and never a path. The PIN is never stored, only its scrypt hash and salt. `audit_log` never holds query text, photo content, or names. Test documents are fake SPECIMEN cards.

## Eval impact
First per-type document F1 (arm A2 documents) for the evaluation report.

Built notes (2026-12-13): migrations are `0012` `id_detections`, `0013` documents, `0014` `pin_state` and `audit_log`, `0015` `thumbnails.blurred` (sensitivity is derived from `doc_detections`, no flag column). Passport and licence patterns are masked in all OCR text. A photo of type `other` is blurred but has no `documents` entity, so `pp doc reveal` cannot open it (owner decision open). Old sharp thumbnail pages may stay in the DB file until a vacuum: phase 06 sweep must check. Measured (synthetic SPECIMEN cards, easy noise, seed 1; `docs/eval-reports/phase-04-documents.md`): F1 1.000 for all four types with the fake engine (40 entities) and the real RapidOCR engine (8 entities); hard noise and real cards `not measured`.

## Done
- [x] Criteria pass, CI green (real-card results `not measured`)
- [ ] Coverage gate met
- [ ] Tracker updated
