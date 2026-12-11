# 01 — Foundations and L0
- status: not started
- branch: phase/01-foundations
- arch: architecture.md §3, §4, §5, §6 (time), §10

## Goal
Build the repo, config, encrypted DB with migrations and one Writer, the scanner, hashing, EXIF time, thumbnails, the job table, and `pp doctor`. Add a first synthetic generator (500 photos).

## Concepts
- One-writer queue for SQLite (SQLite WAL docs) → `db/writer.py`
- Idempotent jobs keyed by content hash (design) → `ingest/jobs.py`
- Time resolution order and confidence (EXIF spec, WhatsApp naming) → `perception/exif_time.py`
- Property-based testing (Hypothesis) → `tests/property/`

## Scope
In: `pyproject.toml`, `config.py`, `db/*`, `sql/schema/0001_init.sql`, scanner, hashing, `exif_time.py`, `thumbs.py`, `jobs.py`, `workers.py`, `pp doctor`, `pp scan`, generator v0, CI tier 1.
Out: embeddings, faces, OCR (phase 02+), UI.

## Acceptance criteria
- Given a folder scanned twice, when `pp scan` runs the second time, then zero new jobs are created.
- Given a worker killed mid-index, when it restarts, then all jobs finish and no row is duplicated.
- Given a random aware datetime written to EXIF, when parsed back, then it is exact to 1 s.
- Given a WhatsApp-named file with no EXIF, when time is resolved, then `time_source = filename` and confidence ≤ 0.4.
- Given `pp doctor`, when run, then it reports SQLite version, vec version, FTS5, trigram, cipher status, and WAL mode.
- Given 4 concurrent readers and one Writer, when run, then no `database is locked` error appears.

## Tasks (one task = one session)
Mode: AI = AI writes tests + code and explains · You-test = I write tests, AI writes code · You = I write both, AI hints + reviews

### 1.1 Repo, config, CI — AI
Tests (TDD order): 1. test_settings_load_defaults_when_env_empty 2. test_settings_override_when_pp_env_set
Build: `pyproject.toml`, `config.py`, GitHub Actions tier 1.

### 1.2 DB connect, migrate, Writer — AI
Tests: 1. test_migrate_applies_in_order_when_db_empty 2. test_migrate_rejects_changed_checksum 3. test_writer_serialises_writes_when_called_from_threads
Build: `db/connection.py`, `migrate.py`, `writer.py`, `0001_init.sql`.

### 1.3 Time resolution — You-test
Tests: 1. test_exif_offset_used_when_present 2. test_home_timezone_used_when_offset_missing 3. test_filename_date_used_when_no_exif 4. test_mtime_used_when_nothing_else 5. property: exif round-trip
Build: `perception/exif_time.py`, `source_classify.py`.

### 1.4 Scanner, hashing, jobs — AI
Tests: 1. test_scan_creates_jobs_once_when_run_twice 2. test_rename_updates_path_only 3. test_stale_running_job_resets_after_timeout
Build: `ingest/scanner.py`, `hashing.py`, `jobs.py`, `workers.py`.

### 1.5 Thumbnails and `pp doctor` — AI
Tests: 1. test_thumbnail_has_no_gps_when_source_has_gps 2. test_doctor_reports_failure_when_extension_loading_off
Build: `perception/thumbs.py`, `cli.py`.

### 1.6 Synthetic generator v0 — You-test
Tests: 1. test_generator_is_deterministic_when_seed_fixed 2. test_ground_truth_lists_every_photo
Build: `eval/generator/`.

## Interfaces
`Writer.submit(fn) -> Future`; `resolve_time(path, exif, tz) -> ResolvedTime`; `enqueue(content_hash, stage, model_version) -> bool`.

## Security notes
Photos are served by ID only. Thumbnails drop GPS. Key comes from the keyring, never from a file in the repo.

## Eval impact
Generator v0 is the base for all later gates.

## Done
- [ ] Criteria pass, CI green
- [ ] Coverage gate met
- [ ] Tracker updated
