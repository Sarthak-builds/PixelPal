# 00 — Spikes and ADRs
- status: not started
- branch: phase/00-spikes
- arch: architecture.md §5, §6, §8, §18

## Goal
Answer the five unverified risks with measured numbers. Each spike ends in one ADR. After this phase the encryption option, the face threshold, and the OCR route are decided.

## Concepts
- Extension loading inside an encrypted DB (SQLCipher docs, sqlite-vec docs) → `spikes/s1_*`
- Embedding throughput and dtype safety (EmbeddingGemma 2 card) → `spikes/s2_*`
- Face verification thresholds, ROC trade-off (SFace card) → `spikes/s3_*`
- OCR on photographed cards (PP-OCRv5 docs) → `spikes/s4_*`
- Date parsing under a fixed relative base (dateparser docs) → `spikes/s5_*`

## Scope
In: six throwaway scripts under `spikes/`, a measured result table per spike, one ADR per result.
Out: product code. No spike code enters `src/`.

## Acceptance criteria
- Given a Windows machine, when S1 runs options A and C (B is dropped, ADR 0005), then each option reports pass or fail for: SQLCipher key, `sqlite_vec.load`, KNN query, canary grep on the DB file and WAL.
- Given 100 synthetic images, when S2 runs at budgets 280 and 1120 with batch 8/16/32 in bf16 and fp32, then images per second and NaN count are recorded. bf16 vs fp32 cosine is ≥ 0.99.
- Given 200 labelled faces, when S3 sweeps the cosine threshold, then the chosen value and its merge and split rates are recorded.
- Given 20 specimen cards, when S4 runs PaddleOCR (or RapidOCR), then per-card text recall and install steps are recorded.
- Given a fixed `RELATIVE_BASE`, when S5 parses a golden table of date phrases, then the pass count and the failing phrases are recorded.
- Given a Windows laptop, when S6 runs each launcher option, then hotkey conflicts, time to show the window, and focus behaviour are recorded.
- Given all spikes done, when this phase closes, then five ADRs exist with measured numbers.

## Tasks (one task = one session)
Mode: AI = AI writes tests + code and explains · You-test = I write tests, AI writes code · You = I write both, AI hints + reviews

### 0.1 S1 SQLCipher + sqlite-vec on Windows — AI
Tests (TDD order): 1. test_cipher_wrong_key_fails_when_key_is_wrong 2. test_vec_knn_returns_nearest_when_loaded_in_cipher_connection 3. test_canary_absent_from_file_when_cipher_on
Build: `spikes/s1_cipher_vec.py`, ADR draft.

### 0.2 S2 EmbeddingGemma 2 throughput — AI
Tests: 1. test_embeddings_have_no_nan_when_bf16 2. test_vectors_are_unit_norm_when_normalised
Build: `spikes/s2_embed_bench.py`, results table.

### 0.3 S3 SFace threshold — AI builds the tool, owner labels the faces (owner changed the mode on 2026-12-13)
Tests: 1. test_sweep_reports_no_errors_when_clusters_are_separated (and 5 more on `sweep_thresholds` / `choose_threshold`), 2. test_extract_refuses_output_dir_when_inside_repo, 3. test_labels_come_from_folder_names_when_crops_are_sorted
Names changed from the first plan (`s3_face_threshold.py`, ROC points): the tool prints a table of false-merge and split rates per threshold, which answers the same question. Build: `spikes/s3_threshold.py`, `s3_faces.py`, `s3_extract.py`, `s3_sweep.py`. The owner labels about 200 faces on the owner's machine (the agent never reads real photos); see `spikes/s3_results.md`.

### 0.4 S4 OCR on specimen cards — AI
Tests: 1. test_ocr_reads_specimen_number_when_card_is_clean
Build: `spikes/s4_ocr.py`. Cards are fake and watermarked.

### 0.5 S5 dateparser golden table — AI (was You-test; owner changed the mode on 2026-12-13)
Tests: 1. test_phrase_resolves_to_expected_range_when_base_is_fixed (one row per phrase)
Build: `spikes/s5_dates.py`.

### 0.6 S6 Floating launcher on Windows — AI
Tests: 1. test_hotkey_opens_window_when_pressed 2. test_window_shows_answer_when_api_returns_result
Build: `spikes/s6_launcher.py`. Compare library options (each new dependency needs owner approval). Records hotkey conflicts, start time, and focus behaviour.

### 0.7 ADR write-up — You
Write the ADRs from the numbers. AI hints and reviews only.

## Interfaces
None.

## Security notes
Spike data (faces, cards) stays git-ignored. Cards are fake.

## Eval impact
Sets the face threshold, the OCR route, and the first throughput numbers for the eval plan.

## Done
- [ ] All criteria pass and numbers are written down
- [ ] Five ADRs written
- [ ] CI green
- [ ] Tracker updated
