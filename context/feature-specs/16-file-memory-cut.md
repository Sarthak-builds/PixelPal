# 16 — Cut and replace (photo product to file memory)
- status: built (16.1 to 16.7); committed; owner review open
- branch: phase/16-file-memory-cut (from main at PR #33)
- arch: architecture.md "File memory architecture"
- adr: 0026 (replace), 0027 (local, English), 0028 (data model), 0029 (redaction), 0030 (organiser, MCP), 0031 (embedder), 0032 (packaging)

## Goal
Remove the photo product from the main line and leave a clean, green base for the file memory. Keep the parts that already give trust: encrypted DB, migrations, jobs, keyring, token security, facts, provenance, corrections, undo, forget, audit, eval harness, launcher shell, CLI shell, API shell. Nothing is lost: the archive tag holds the photo code.

## Concepts
- Archive tag then hard removal (ADR 0025 pattern) → git tag `archive/photo-people-core-v1`
- Migrations are never edited; a new migration drops tables (CLAUDE.md §9) → `sql/schema/0031_*.sql`
- A test goes only with the feature it tests (CLAUDE.md §9)

## Scope
In: tag; delete photo modules, tests, SQL, templates, wizard steps, photo query intents, photo eval generator and gates; new default DB file and keyring entry; migration 0031; `pp` help text; README and CLAUDE.md sync (done with this spec).
Out: any new file feature (phase 17). The landing site text (the owner writes the "moved" notice). Pushing the tag (needs the owner's yes).
Remove list (module level, confirmed by grep in 16.1): `perception/` face and image-embedding code, `memory/{people*,faces_assign,episodes*,places*,home*,trips*}`, `query/{find_photos,intents_photos,intents_episodes}`, photo ingest stages, `api/` People, Photos, face editor and wizard photo pages, `setup/` photo steps, `reference_records.py`, `scripts/build_reference.py`, `faces`, `embed`, `ocr` extras.
Keep list: `db/`, `security/`, `ingest/jobs.py` and `workers.py` (stage-agnostic parts), `memory/{facts,predicates,derivations,audit}` (predicate registry empty until phase 19), `db/tombstones.py`, `query/fuse.py`, `api/` shell and token, `launcher/`, `cli.py`, `doctor.py`, `eval/` harness (`tiers`, `gates`, `runs`, general metrics).
Removed after the spec was written (owner 2026-12-24 for the four commands; the rest follows because it acted only on photos or on Hinglish): `pp forget`, `explain`, `correct`, `facts` and `memory/{forget*,provenance,corrections,undo,review,service}` (phases 19 and 20 build them for files); `query/{plan,normalize,slots,render,log,sessions,runner}` (phase 18); `ingest/hashing.py` (phase 17); `setup/` and the `config.toml` source (wizard only); `eval/world_db`, `scoring`.
The guard test skips applied migrations, their rebuild test, and `tests/unit/content_rows.py` (until 16.5).

## Acceptance criteria
- Given the repo after the cut, when searched, then no module, SQL file, template or CLI command mentions faces, people, places, episodes, EXIF, camera or photos (except docs marked archived).
- Given the archive tag, when checked out, then the photo product runs as before.
- Given `uv run pp init` on a clean profile, when run, then it creates a new DB file and a new keyring entry, and never opens the old photo DB path.
- Given the owner's old photo DB, when the new code runs, then the old file is not read, written or migrated.
- Given a new DB, when migrations apply, then 0001 to 0030 apply unchanged, 0031 drops the photo tables, and no photo table remains.
- Given `uv run pytest -m "not integration"`, `ruff`, `mypy src`, then all pass and coverage is at least 80%.
- Given `uv run pp eval --tier 2`, when run, then it reports "no gates yet" and exits 0 (gates return in phases 17 to 20).

## Tasks (one task = one ticket = one session)
Mode: AI = AI writes tests + code and explains (owner decision: all phase tickets run in mode AI).
Order: 16.1 → {16.2, 16.3} → 16.4 → 16.5 → 16.6 → 16.7.

### 16.1 Archive tag and removal inventory — AI
**Blocked by:** none.
Tests: 1. test_photo_modules_are_absent_when_cut_is_done (a guard test over `src/`, `sql/`, `tests/`; red first, lists every leftover).
Build: local tag `archive/photo-people-core-v1`; `docs/archive.md` entry; the guard test with the forbidden-name list.
Delivers: a red guard test that names exactly what 16.2 and 16.3 must remove.

### 16.2 Remove photo perception, memory and ingest — AI
**Blocked by:** 16.1.
Tests: the guard test goes green for these folders; the full unit suite stays green. A test is deleted only with its feature.
Build: delete the modules in the remove list; fix imports; remove extras `faces`, `embed`, `ocr` from `pyproject.toml` (an approved removal; no new dependency).
Delivers: `src/` holds no photo perception, people, places or episodes code.

### 16.3 Remove photo query, API, wizard and launcher results — AI
**Blocked by:** 16.1.
Tests: 1. test_api_serves_the_start_page_when_no_files_are_indexed 2. test_cli_help_lists_only_kept_commands.
Build: delete photo intents and pages; keep the API shell, token, launcher shell and CLI shell.
Delivers: `pp serve` starts with an empty home page; `pp --help` shows only kept commands.

### 16.4 New defaults: DB file and keyring entry — AI
**Blocked by:** 16.2, 16.3.
Tests: 1. test_init_creates_new_db_when_old_database_exists 2. test_init_never_opens_old_db_path 3. test_keyring_entry_name_differs_from_earlier_product 4. test_backup_keeps_earlier_snapshots_when_pruning.
Build: `config.py` default `memory.db`, keyring accounts `file-db-key` and `file-id-hmac-key`, backup names `memory-*.db` (so pruning never deletes an earlier snapshot).
Delivers: a clean profile for the file memory.

### 16.5 Migration 0031 drops photo tables — AI
**Blocked by:** 16.4.
Tests: 1. test_migrate_drops_photo_tables_when_0031_applies 2. test_migrate_rejects_file_when_checksum_changed (existing) 3. test_forget_audit_survives_when_photo_tables_dropped.
Build: `sql/schema/0031_drop_photo_tables.sql`. Do not edit 0001–0030. It must also rebuild `files` and `jobs` (their rows point at `photos`) and widen the `tombstones.kind` check (today `photo`, `faces`, `document`). Then delete `tests/unit/content_rows.py` and its guard exclusion.
Delivers: a DB with only the kept tables.

### 16.6 Eval cut — AI
**Blocked by:** 16.2.
Tests: 1. test_eval_tier2_reports_no_gates_when_gates_file_is_empty.
Build: remove the photo generator, arms and gates from `eval/`; keep metrics, scoring, tiers, `world_db` base and the CLI; empty `gates.toml` with a comment.
Delivers: the harness runs and reports nothing false.

### 16.7 Docs and tracker sync — AI
**Blocked by:** 16.5.
Tests: none (doc review).
Build: README, CLAUDE.md (project, stack, commands, security wording), `docs/archive.md`, tracker. The owner writes the landing-site notice.
Delivers: docs match the code. Spec drift is resolved in the same branch (CLAUDE.md §6.11).

## Interfaces
None new. `pp` commands that stay: `init`, `doctor`, `backup`, `recover`, `serve`, `launcher`, `eval`.

## Security notes
The old photo DB and its key are not opened, read or deleted. The tag push needs the owner's yes. No raw ID number is stored (ADR 0029 starts in phase 17).

## Eval impact
All photo gates leave. Phase 17 adds the first file gates. Until then every file metric is `not measured`.

## Done
All criteria green. Unit tests, ruff, mypy output shown. Owner reviews the diff. Tracker updated.
