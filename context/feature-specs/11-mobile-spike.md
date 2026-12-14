# 11 — Mobile spike (Expo, Android and iOS)
- status: draft; build started 2026-12-14 (owner: "build it with sub-agents")
- branch: phase/11-mobile-spike
- arch: architecture.md §17 (path), ADR 0023 (framework and structure), ADR 0015 (platforms), ADR 0005 (storage)

## Goal
Find out with measured results if the memory file works on a phone: open the encrypted SQLite file with sqlite-vec in an Expo development build, and get the same rows as Python from the shared SQL. Build the smallest feature-based app that shows it in the emulator. Phone timings, iOS runs, real models: `not measured`.

## Concepts
- Ports and adapters (database, embedder, OCR behind interfaces) → `mobile/src/core/`, `src/features/*/ports.ts`
- Feature-based modules with one public API → `mobile/src/features/<name>/index.ts`
- Single source of truth by generation (sql/, design.md, golden data) → `scripts/`, `mobile/scripts/`
- Row parity test between runtimes → `mobile/src/features/parity/`

## Scope
In: Expo project (TypeScript strict, lint, Jest), shared SQL sync with drift check, token generation, fixture exporter, database adapter (S7a), row-parity runner (S7d), embedder and OCR ports with fakes (S7b, S7c are harness only), one search feature screen, emulator run, go or no-go ADR.
Out: query parser port, real embedder or OCR model runs (needs model files; owner), scanning with MediaStore and WorkManager, real photos, iOS builds and runs (needs a Mac or EAS and an Apple account), Mac, LLM (phase 10).
Grill decisions (2026-12-14): Expo over Flutter; both phones from one codebase; feature-based, separation of concerns, single source of truth (ADR 0023); emulator proves correctness only, timings `not measured`; spike-only libraries; synthetic data only; mode `AI`; Haiku sub-agents for scripts and small features, the main agent for toolchain and native setup; folders on D: for caches and the AVD.

## Acceptance criteria
- Given the synthetic encrypted DB and the test key, when the app opens it, then the schema version and a row count are read (S7a).
- Given sqlite-vec in the build, when a KNN query runs on the synthetic vectors, then the nearest ids equal Python's (S7a).
- Given the SQL files in `sql/`, when the sync check runs after an edit, then it fails until the sync runs again.
- Given the exported plan rows, when the app runs the same SQL with the same parameters, then every row equals Python's (S7d).
- Given `context/design.md`, when tokens are generated, then `tokens.css` and `tokens.ts` hold the same values.
- Given the search screen, when a keyword is typed in the emulator, then results come from the DB through the port, and no screen holds SQL.
- Given the dependency rules, when the lint check runs, then a feature that imports another feature's internals fails it.
- Given the build, when scanned, then it holds no network call and no real photo.

## Tasks (one task = one session; mode `AI` for all)
Order: 11.1 first (toolchain and go or no-go for sqlite-vec). 11.2 to 11.4 are scripts and can run beside 11.1.

### 11.1 Scaffold, toolchain, S7a go or no-go
Tests: 1. test_boundaries_lint_fails_when_feature_imports_another_feature 2. test_db_opens_when_key_is_correct (device or emulator run) 3. test_knn_matches_python_when_vectors_are_the_same
Build: Expo app in `mobile/`, folder rules, `op-sqlite` development build, emulator on D:, result in `spikes/mobile/s7a_results.md`.

### 11.2 Fixture exporter (Python)
Tests: 1. test_export_is_repeatable_when_seed_fixed 2. test_export_has_no_real_data_or_raw_id
Build: `scripts/export_mobile_fixtures.py`: encrypted synthetic DB (test key), KNN probe vectors with expected ids, plan rows for the intent SQL.

### 11.3 SQL sync and drift check
Tests: 1. test_sync_copies_every_sql_file 2. test_check_fails_when_a_file_differs
Build: `mobile/scripts/sync-sql` and `--check`.

### 11.4 Token generation
Tests: 1. test_tokens_ts_has_same_values_as_css
Build: extend `scripts/gen_tokens.py` to write `mobile/src/shared/theme/tokens.ts`.

### 11.5 Database port and adapter (S7a)
Tests: 1. test_port_returns_rows_when_query_is_valid 2. test_adapter_rejects_wrong_key
Build: `core/database` (port in `shared`, adapter on `op-sqlite`), loaded from `assets/sql`.

### 11.6 Row parity runner (S7d)
Tests: 1. test_all_plan_rows_equal_python_rows
Build: `features/parity`: runs fixture plans, reports the mismatch count.

### 11.7 Embedder and OCR ports with fakes (S7b, S7c harness)
Tests: 1. test_fake_embedder_is_unit_length 2. test_cosine_check_reports_pass_and_fail
Build: ports, fakes, cosine probe harness. Real model runs are `not measured`.

### 11.8 Search feature screen
Tests: 1. test_search_hook_returns_results_from_port 2. test_screen_shows_empty_state_when_no_result
Build: `features/search` (ui, hooks, domain, ports) using tokens.

### 11.9 Report and ADR
Build: `spikes/mobile/s7_results.md`, ADR 0024 go or no-go, tracker, glossary.

## Interfaces
Ports: `Database.query(sql, params)`, `Embedder.embed(text)`, `Ocr.read(image)`. Commands (planned): `npm run lint`, `npm test`, `npm run sync:sql`, `npm run android`.

## Security notes
Synthetic data and a fixed test key only. No network calls. Photos by id only, as in ADR 0015. The spike DB is never a real gallery.

## Eval impact
No quality metric. Gates (architecture §17): row parity, KNN parity, cosine ≥ 0.99 (S7b, `not measured`). Phone timings: `not measured`.

## Done
All criteria green; lint, types, and tests shown; result file and ADR written; tracker updated; owner approves.
