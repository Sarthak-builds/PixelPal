# 02 — Search
- status: not started
- branch: phase/02-search
- arch: architecture.md §6 (embedder, OCR, masking), §8 (`find_photos`)
- adr: 0007, 0009 (models, gated by spikes S2 and S4), 0014 (`find_photos`), 0016

## Goal
Add image and text embeddings, gated OCR with ID masking, FTS5, and hybrid search by RRF. Expose `pp ask` for `find_photos` only.

## Concepts
- Shared text-image embedding space (EmbeddingGemma 2 card) → `perception/embedder.py`
- Reciprocal rank fusion, k = 60 (Cormack 2009) → `query/fuse.py`
- Masking before storage (UIDAI masked Aadhaar) → `perception/masking.py`
- External-content FTS5 with triggers (SQLite FTS5 docs) → `sql/schema/`

## Scope
In: embedder, `vec_img_*`, `vec_txt_*`, OCR gate, masking, FTS5 + trigram, hybrid search SQL, `pp ask` for `find_photos`.
Out: faces, documents as entities, episodes, intents other than `find_photos`, fact search and `vec_txt_fact` (phase 07). OCR languages: English and Hindi only.

## Acceptance criteria
- Given 10k embeddings, when checked, then there is no NaN or Inf and every norm is 1 ± 1e-3.
- Given OCR text with a valid 12-digit Aadhaar number, when stored, then only the masked form exists in the DB.
- Given a DB-wide regex sweep, when run after indexing synthetic cards, then zero unmasked Verhoeff-valid 12-digit strings are found.
- Given 10k random FTS insert, update, and delete cycles, when `integrity-check` runs, then it passes.
- Given OCR text with an ID number, when indexing runs, then the raw text never appears in the DB, a log, or a test output.
- Given 100k random unit vectors and a year filter, when KNN runs on the owner's machine, then p95 < 150 ms.
- Given synthetic object and OCR queries, when `pp ask` runs, then recall@10 is recorded.
- Given a Hindi OCR string, when indexed, then the golden FTS test passes.

## Tasks (one task = one session)
Mode: AI = AI writes tests + code and explains · You-test = I write tests, AI writes code · You = I write both, AI hints + reviews

### 2.1 Embedder wrapper — AI
Tests (TDD order): 1. test_vectors_are_unit_norm_when_encoded 2. test_embedder_refuses_fp16
Build: `perception/embedder.py` (model id, device, and dtype from config; one model at a time; bf16 or fp32), `vec_img_eg2_768`. The model follows the spike S2 result.

### 2.2 ID masking — You
Tests: 1. test_aadhaar_masked_when_checksum_valid 2. test_pan_masked_when_pattern_matches 3. test_ocr_digit_confusions_normalised 4. property: no unmasked valid number survives
Build: `perception/masking.py`, `id_docs.py` (regex part).
AI hints and reviews only.

### 2.3 OCR gate and storage — AI
Tests: 1. test_ocr_skipped_when_photo_has_no_text_boxes 2. test_only_masked_text_stored
Build: `perception/ocr.py`, `photo_text`.

### 2.4 FTS5 and trigram — AI
Tests: 1. test_fts_consistent_after_random_updates 2. test_trigram_matches_substring
Build: schema, triggers, FTS5 `secure-delete` on (ADR 0005).

### 2.5 RRF hybrid search — You-test
Tests: 1. test_rrf_ranks_item_in_both_lists_first 2. test_hard_filter_applied_before_ranking 3. test_small_candidate_set_uses_exact_numpy
Build: `query/fuse.py`, `sql/queries/find_photos_rrf.sql`.

### 2.6 `pp ask` — AI
Tests: 1. test_ask_returns_photo_ids_and_provenance
Build: `cli.py`, `memory/service.py` (search only).

## Interfaces
`embed_images(images: list[bytes]) -> ndarray` (pure function, no paths; ADR 0007); `mask_ids(text) -> MaskedText`; `rrf(lists, k=60) -> list[int]`.

## Security notes
Masking runs before any write. OCR text is data. Never log raw OCR text.

## Eval impact
First recall@k numbers for arms A1 and A2.

## Done
- [ ] Criteria pass, CI green
- [ ] Coverage gate met
- [ ] Tracker updated
