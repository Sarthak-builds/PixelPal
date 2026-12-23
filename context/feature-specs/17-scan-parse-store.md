# 17 — Scan, parse, redact, store; synthetic computer v0
- status: not started (spec written 2026-12-24; blocked by phase 16)
- branch: phase/17-scan-parse-store
- arch: architecture.md "File memory architecture"
- adr: 0027 (local, English), 0028 (data model), 0029 (redaction), 0032 (packaging)

## Goal
Index files safely. Walk approved roots, identify each file by file id and content hash, parse it to text, redact secrets, and store the redacted text with a status. Build the first synthetic computer with exact ground truth. Chunking, embeddings and search are phase 18.

## Concepts
- Roots, excludes, and no reads outside a root (ADR 0029, 0030) → `files/roots.py`
- File identity by Windows file id plus hash, so a rename is not a new file (NTFS file id) → `files/scanner.py`
- Idempotent jobs keyed by `(content_hash, stage, model_id)` (ADR 0007, 0010) → `ingest/jobs.py`
- Pure parse and redact functions with no DB (architecture rules) → `parse/`, `redact/`
- Hostile files are data: a parser crash or a bomb must not stop the scan → `parse/guard.py`
- Synthetic ground truth (ADR 0016) → `eval/generator/files.py`

## Scope
In: roots and excludes, migration 0032 (`roots`, `files`, `file_versions`, `file_texts`), scanner, parsers for txt, md, code, docx, xlsx, pptx and PDF with a text layer, `needs_ocr` status, skip list and redaction, `pp scan`, `pp index` (parse and redact stages), `pp files` (counts only), `pp doctor` additions, synthetic computer v0, first file gates (tier 2).
Out: chunking, embeddings, search, facts, OCR pack, Docling pack, file watcher (periodic scan only), UI, MCP, organiser.
New dependencies **need the owner's approval before 17.4**: `markitdown` (with the docx, xlsx, pptx extras), `pypdfium2`, `charset-normalizer`. Tree-sitter comes in phase 18.

## Acceptance criteria
- Given a root scanned twice, when `pp scan` runs again, then zero new jobs are created.
- Given a file renamed or moved inside a root, when scanned, then the file keeps its id, its path updates, and no parse job is added.
- Given a file edited in place, when scanned, then a new file version and a new parse job appear, and the old version stays.
- Given a file that disappears, when scanned, then its status is `missing` and its rows stay until forget.
- Given a path under Windows, Program Files, AppData, `.git`, `node_modules`, a virtualenv, or a cloud-only placeholder, when scanned, then it is skipped and counted, never read.
- Given a root that is a system folder, when added, then it is refused.
- Given `.env`, `*.pem`, `*.key`, `id_rsa*` or a password export, when scanned, then status is `skipped` with a reason code and no byte is read into the DB.
- Given text with a private-key block, an API key shape, a Luhn-valid card number, or a national ID with its context word, when parsed, then the stored text holds `[REDACTED:<kind>]` and the raw value is nowhere in the DB, FTS tables, logs or the WAL (DB-wide sweep).
- Given a PDF without a text layer, when parsed, then status is `needs_ocr` and no text is stored.
- Given a password-protected or corrupt file, when parsed, then status is `unreadable` and the scan goes on.
- Given a parser that raises or runs too long, when parsed, then only that file fails, with a reason code.
- Given a source root, when `pp scan` and `pp index` run, then no file in it is written, moved or deleted.
- Given a worker killed mid-index, when it restarts, then all jobs finish and no row is duplicated.
- Given the synthetic computer with seed 1, 2, 3, when indexed, then every injected file reaches its expected status and every injected secret is redacted.

## Tasks (one task = one ticket = one session)
Mode: AI for all tickets (owner decision for this project).
Order: 17.1 → 17.2 → 17.3; 17.4 and 17.5 are pure and can run beside 17.2 and 17.3; 17.6 after 17.4 and 17.5; 17.7 after 17.3, 17.4, 17.5; 17.8 after 17.7.

### 17.1 Roots and excludes — AI
**Blocked by:** phase 16.
Tests: 1. test_default_roots_are_documents_downloads_desktop 2. test_path_is_excluded_when_under_appdata 3. test_root_is_refused_when_it_is_a_system_folder 4. test_path_is_skipped_when_cloud_placeholder_attribute_set.
Build: `files/roots.py` (pure, config-driven rules), `config.py` fields.
Delivers: one function `classify_path(path) -> include | skip(reason)`.

### 17.2 Migration 0032: file tables — AI
**Blocked by:** 16.5.
Tests: 1. test_migrate_creates_file_tables_when_0032_applies 2. test_file_id_is_unique_per_volume 3. test_file_version_links_to_file.
Build: `sql/schema/0032_files.sql` (`roots`, `files`, `file_versions`, `file_texts` with `status` and `reason`). Migration 0031 keeps a `files` table with photo-era columns: 0032 drops it first, and `select_present_file.sql` follows the new table.
Delivers: tables for L0.

### 17.3 Scanner — AI
**Blocked by:** 17.1, 17.2.
Tests: 1. test_scan_creates_jobs_once_when_run_twice 2. test_path_updates_and_no_job_is_added_when_file_is_renamed 3. test_new_version_is_created_when_file_is_edited 4. test_file_is_marked_missing_when_removed 5. test_file_is_skipped_until_stable_when_mtime_is_recent 6. test_locked_file_is_counted_when_it_cannot_be_opened 7. test_root_is_unchanged_when_scan_runs.
Build: `files/scanner.py` (file id via `os.stat`, hash by streaming), job enqueue.
Delivers: `pp scan` with counts only (no paths in output).

### 17.4 Parsers — AI
**Blocked by:** owner approval of the new dependencies; 17.1.
Tests: 1. test_text_file_is_decoded_when_encoding_is_not_utf8 2. test_docx_text_is_extracted 3. test_xlsx_cells_become_text 4. test_pptx_slide_text_and_notes_are_extracted 5. test_pdf_text_is_extracted_when_text_layer_exists 6. test_pdf_is_marked_needs_ocr_when_no_text_layer 7. test_file_is_unreadable_when_password_protected 8. test_parser_failure_is_isolated_when_file_is_hostile (size cap and time cap are start values).
Build: `parse/` (pure), `parse/guard.py` (timeout and size cap, run in a worker).
Delivers: `parse(file_bytes, kind) -> ParseResult(text, status, reason)`.

### 17.5 Skip list and redaction — AI
**Blocked by:** 17.1.
Tests: 1. test_file_is_skipped_when_name_is_env_file 2. test_private_key_block_is_redacted 3. test_card_number_is_redacted_when_luhn_valid 4. test_digits_are_kept_when_luhn_fails 5. test_national_id_is_redacted_only_with_context_word 6. test_secret_assignment_is_redacted 7. golden table of patterns (data in config) 8. test_db_holds_no_raw_secret_when_synthetic_computer_is_indexed (DB-wide sweep, WAL included).
Build: `redact/` (pure), patterns in config, skip list in `files/roots.py`.
Delivers: `redact(text) -> RedactedText(text, kinds_found)`.

### 17.6 Synthetic computer v0 — AI
**Blocked by:** 17.4, 17.5.
Tests: 1. test_generator_is_deterministic_when_seed_is_same 2. test_ground_truth_lists_every_injected_item.
Build: `eval/generator/files.py`: about 300 files (docx, pdf with and without text layer, md, code, xlsx, pptx), duplicates, version chains, injected secrets and IDs, hostile files; ground-truth JSON.
Delivers: a reproducible fake computer with exact answers.

### 17.7 `pp index` parse and redact stages — AI
**Blocked by:** 17.3, 17.4, 17.5.
Tests: 1. test_index_stores_redacted_text_when_file_is_parsed 2. test_index_resumes_without_duplicates_when_killed 3. test_index_marks_needs_ocr_for_scanned_pdf.
Build: stages in `ingest/stages.py`, wired into `workers.py`.
Delivers: `pp scan && pp index` fills `file_texts`.

### 17.8 `pp files`, `pp doctor`, first gates — AI
**Blocked by:** 17.7.
Tests: 1. test_files_command_prints_counts_only 2. test_doctor_reports_roots_and_free_disk 3. gate tests for status accuracy, redaction sweep, idempotence.
Build: `pp files`, doctor lines, tier-2 gates in `eval/gates.toml` (values from real runs only).
Delivers: first measured file gates on the synthetic computer.

## Interfaces
`pp scan`, `pp index`, `pp files` (counts only, no paths, no text). Python: `classify_path`, `parse`, `redact`, `scan_roots`. All take typed arguments (Pydantic at boundaries).

## Security notes
Never read outside a root. Never print a path or text in CLI output or logs (counts and reason codes only). File text is data. Parsers run with caps and are isolated. Redaction runs before any write. No egress.

## Eval impact
New tier-2 gates: status accuracy, redaction sweep (0 raw secrets), idempotence, resume. Values `not measured` until the first real run.

## Done
All criteria green on seeds 1, 2, 3. Unit tests, ruff, mypy shown. Report `docs/eval-reports/17-scan-parse-store.md` written from real output. Owner runs `pp scan` on a small real folder (counts only). Tracker updated.
