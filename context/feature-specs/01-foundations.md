# 01 — Foundations and L0
- status: done (PR #12 merged 2026-12-13)
- branch: phase/01-foundations
- arch: architecture.md §3, §4, §5, §6 (time), §10
- adr: 0002 (CI first), 0004 (SQL, Writer, migrations), 0005 (key, backup), 0006, 0007, 0008 (time), 0010 (ingestion), 0016 (generator)

## Goal
Build the repo, config, CI, encrypted DB with migrations and one Writer, the key and recovery code, the scanner, hashing, EXIF time, thumbnails, the job table, `pp init`, `pp backup`, and `pp doctor`. Add a first synthetic generator (500 photos of injected observations).

## Concepts
- One-writer queue for SQLite (SQLite WAL docs) → `db/writer.py`
- Idempotent jobs keyed by `(content_hash, stage, model_id)` (ADR 0007, 0010) → `ingest/jobs.py`
- Key in the OS keyring plus a recovery code (ADR 0005) → `security/keys.py`
- Time resolution order and confidence (EXIF spec, WhatsApp naming) → `perception/exif_time.py`
- Property-based testing (Hypothesis) → `tests/property/`

## Scope
In: `pyproject.toml`, `config.py`, `db/*`, `security/keys.py`, `sql/schema/0001_init.sql`, scanner, hashing, `exif_time.py`, `thumbs.py`, `jobs.py`, `workers.py`, `pp init`, `pp scan`, `pp index` (stage loop only), `pp backup`, `pp doctor`, generator v0, CI tier 1 (first task), coverage gate (80%, confirmed here).
Out: embeddings, faces, OCR (phase 02+), UI, file watcher (dropped, ADR 0010).

## Acceptance criteria
- Given a folder scanned twice, when `pp scan` runs the second time, then zero new jobs are created.
- Given a worker killed mid-index, when it restarts, then all jobs finish and no row is duplicated.
- Given a random aware datetime written to EXIF, when parsed back, then it is exact to 1 s.
- Given a WhatsApp-named file with no EXIF, when time is resolved, then `time_source = filename` and confidence ≤ 0.4.
- Given a source folder, when `pp scan` and `pp index` run, then no file in it is written, moved, or deleted.
- Given a file that disappears, when the next scan runs, then it is marked `missing` and its photo row stays.
- Given `pp init`, when run, then the key is in the keyring and a recovery code is shown once and never stored.
- Given `pp backup` run 4 times, when done, then 3 snapshots remain.
- Given `pp doctor`, when run, then it reports SQLite version, vec version, FTS5, trigram, cipher status, WAL mode, source folders, and free disk space.
- Given 4 concurrent readers and one Writer, when run, then no `database is locked` error appears.

## Tasks (one task = one ticket = one session)
Mode: AI = AI writes tests + code and explains · You-test = I write tests, AI writes code · You = I write both, AI hints + reviews
Order (blocking edges): 1.1 → 1.2 → {1.3, 1.4, 1.9, 1.11} → 1.6 → 1.7 → 1.8. Also 1.1 → 1.5 (joins at 1.7) and 1.1 → 1.10.
Parallel trial: after 1.2, tickets 1.3, 1.4, 1.9 may run as sub-agents (`/implement-spec`). Owner approval, 2026-12-13: sub-agents may commit on their own worktree branches and merge into `phase/01-foundations`. Every push, PR, and any change to `main` still needs the owner's yes. Tickets 1.5 and 1.10 are the owner's (`You-test`). Tickets 1.1 and 1.2 run interactively.

### 1.1 Repo skeleton, config, CI — AI
**Blocked by:** none.
Tests (TDD order): 1. test_settings_load_defaults_when_env_empty 2. test_settings_override_when_pp_env_set
Build: `pyproject.toml`, `config.py`, GitHub Actions tier 1 (ruff, mypy, unit tests, 80% coverage gate; ADR 0002). Dev tools approved: pytest, hypothesis, syrupy, ruff, mypy.
Delivers: `uv sync`, `pytest`, `ruff`, `mypy` run green on a PR in CI.

### 1.2 Encrypted DB, migration, `pp init` — AI
**Blocked by:** 1.1.
Tests: 1. test_migrate_applies_in_order_when_db_empty 2. test_migrate_rejects_file_when_checksum_changed 3. test_open_fails_when_key_is_wrong 4. test_init_shows_recovery_code_once_when_run_twice and test_init_stores_only_the_key_when_run (fake key store). Also written: rollback of a failed migration, duplicate versions, key validation, safety pragmas, init refuses an existing DB and cleans up after a failure, `photos` table columns, recovery code format, keyring round trip (integration).
Build: `db/connection.py`, `db/migrate.py`, `db/init.py`, `security/keys.py`, `sql/schema/0001_init.sql` (`photos` only, with `time_source` and confidence columns, ADR 0008), `pp init`. Cipher plan A with a 64-char hex key (spike S1, ADR 0005).
Delivers: `pp init` creates an encrypted `pixelpal.db` and the key sits in the keyring.

### 1.3 Single Writer — AI
**Blocked by:** 1.2.
Tests: 1. test_writer_serialises_writes_when_called_from_threads 2. test_no_database_locked_error_when_four_readers_and_one_writer
Build: `db/writer.py`.
Delivers: writes from many threads run one at a time; readers are never blocked.

### 1.4 `pp backup` with 3 snapshots — AI
**Blocked by:** 1.2.
Tests: 1. test_backup_keeps_three_snapshots_when_run_four_times 2. test_backup_opens_with_key_when_restored
Build: `pp backup` (SQLite backup API; ADR 0005).
Delivers: a consistent snapshot per run; only the last 3 stay.

### 1.5 Time resolution — AI (was You-test; owner changed the mode on 2026-12-13)
**Blocked by:** 1.1.
Tests: 1. test_exif_offset_used_when_present 2. test_gps_offset_used_when_exif_has_no_offset 3. test_home_timezone_used_when_offset_missing 4. test_filename_date_used_when_no_exif 5. test_filename_confidence_is_at_most_0_4_when_name_is_whatsapp 6. test_mtime_used_when_nothing_else 7. bad data (zero placeholder, malformed or impossible offset, impossible or implausible dates, spaces, lower-case names) falls to the next source; a naive `mtime_utc` or an unknown home timezone raises `ValueError`; daylight-saving fold and gap choices are fixed by tests 8. property: test_exif_round_trip_is_exact_when_written_with_an_offset (Hypothesis).
Build: `perception/exif_time.py` (ADR 0008). `source_classify.py` is dropped from this ticket: no test needs it, and "camera photo" is decided in the episodes work (ADR 0011). New dependencies approved by the owner: `tzdata` (runtime; Windows has no timezone database) and `hypothesis` (dev).
Delivers: `resolve_time` with the 5-step order, `time_source`, and confidence. It needs no DB.

### 1.6 `pp scan`: photos and files — AI
**Blocked by:** 1.2, 1.3.
Tests: 1. test_scan_creates_jobs_once_when_run_twice 2. test_path_updates_and_no_job_is_added_when_file_is_renamed 3. test_missing_file_marked_missing_when_removed 4. test_file_is_skipped_until_stable_when_mtime_is_recent 5. test_source_folder_is_unchanged_when_scan_runs. Also written: other folders are left alone; a source folder that is not found never turns files missing; a known file that is written again stays present; a file that cannot be read is skipped and counted (`unreadable`), never shown; an edited file is a new photo and is counted (`edited`), and the old photo stays; the CLI prints counts only and refuses clearly.
Build: `ingest/scanner.py`, `ingest/hashing.py`, `ingest/jobs.py` (`enqueue`), `times.py` (`utc_text`), `sql/schema/0002_files_and_jobs.sql` (the `files` and `jobs` tables moved here from 1.7: a scan cannot create jobs without them), `pp scan`. Hashing is synchronous here; async I/O comes with the worker loop in 1.7 (ADR 0010).
Delivers: a scan records photos and files by SHA-256, and a second scan adds zero jobs.

### 1.7 Worker loop and `pp index` with the `exif` stage — AI
**Blocked by:** 1.5, 1.6.
Tests: 1. test_stale_running_job_resets_after_timeout 2. test_killed_worker_resumes_without_duplicate_rows 3. test_exif_stage_writes_taken_at_utc_and_time_source
Build: `ingest/jobs.py` (reset of stuck jobs, status changes; the table and `enqueue` exist from 1.6), `ingest/workers.py`, `pp index` (stage loop, one worker, async file I/O). A job whose photo has no present file (the file was edited or removed) waits as `pending`; it does not fail (decided in the 1.6 review).
Delivers: pending jobs run stage by stage; a killed worker resumes safely.

### 1.8 `thumb` stage — AI
**Blocked by:** 1.7.
Tests: 1. test_thumbnail_has_no_gps_when_source_has_gps
Build: `perception/thumbs.py` (256 px JPEG blobs stored in the DB, no EXIF; ADR 0007). Also: `sql/schema/0003_thumbnails.sql`, `ThumbStage` in `ingest/stages.py`; the scanner now enqueues `exif` and `thumb` jobs; `pp index` runs both stages.
Delivers: thumbnails inside the encrypted DB, with no EXIF and no GPS.

### 1.9 `pp doctor` — AI
**Blocked by:** 1.2.
Tests: 1. test_doctor_reports_failure_when_extension_loading_off 2. test_doctor_reports_cipher_status_and_free_disk
Build: `cli.py` doctor command.
Delivers: one report of SQLite version, vec version, FTS5, trigram, cipher status, WAL mode, source folders, and free disk space.

### 1.10 Synthetic generator v0 — You-test
**Blocked by:** 1.1.
Tests: 1. test_generator_is_deterministic_when_seed_fixed 2. test_ground_truth_lists_every_photo
Build: `eval/generator/`. It injects L0 observations (timeline, EXIF, GPS) with `ground_truth.jsonl`; no models (ADR 0016).
Also: top-level `eval/` package (pytest `pythonpath = ["."]`); noise model: 70% full EXIF, 15% no offset, 15% no EXIF; a third test links the generator to `resolve_time`.
Delivers: 500 photos of seeded observations with exact ground truth.

### 1.11 `pp recover` — AI
**Blocked by:** 1.2.
Tests: 1. test_recover_stores_key_when_recovery_code_is_valid 2. test_recover_refuses_when_code_does_not_open_the_database
Build: `pp recover` (types the recovery code back into the keyring; ADR 0005).
Delivers: a lost keyring entry can be restored from the written recovery code. Added on 2026-12-13 (owner decision: separate ticket, not part of 1.2).

## Interfaces
`Writer.submit(fn) -> Future`; `resolve_time(*, filename, exif, mtime_utc, home_tz) -> ResolvedTime`; `enqueue(conn, content_hash, stage, model_id, now) -> bool`; `scan_folders(folders, writer, now) -> ScanReport`.

## Security notes
Photos are served by ID only. Thumbnails carry no EXIF or GPS. Key comes from the keyring, never from a file in the repo. Logs hold `content_hash` and stage only, never paths.

## Eval impact
Generator v0 is the base for all later gates.

## Done
- [x] Criteria pass, CI green
- [x] Coverage gate met (97.59%)
- [x] Tracker updated
