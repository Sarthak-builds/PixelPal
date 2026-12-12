# S1 results: SQLCipher + sqlite-vec on Windows

Run date: 2026-12-12. Machine: Windows 11, Python 3.12 (uv), wheel versions are pinned in `uv.lock`.
Scripts: `s1_cipher_vec.py`, `test_s1_cipher_vec.py` (6 tests, all pass), `s1_report.py` (numbers below).

## Result table

| Check | Option A (`sqlcipher3-wheels` + `sqlite_vec.load`) | Option C (stdlib `sqlite3` + `sqlite_vec.load`, no cipher) |
|---|---|---|
| SQLCipher key enforced (wrong key fails) | **pass** (`DatabaseError` on open) | not applicable |
| `sqlite_vec.load` | **pass** (`vec_version()` = v0.1.9) | **pass** (v0.1.9) |
| `vec0` KNN query | **pass** (nearest of 3 vectors correct) | **pass** (nearest of 2 vectors correct) |
| Canary absent from DB file | **pass** | fail, as expected (found in DB after checkpoint) |
| Canary absent from `-wal` | **pass** (WAL had 70072 bytes, canary absent) | fail, as expected (found in `-wal` before checkpoint) |
| Canary absent from `-shm` | **pass** (`-shm` holds only the WAL index; the scan finds no canary) | not reported |

Library versions: SQLCipher 4.12.0 community; sqlcipher3 SQLite 3.51.1; stdlib SQLite 3.53.1; sqlite-vec 0.1.9; sqlcipher3-wheels 0.5.7.

Key form: a validated 64-char hex key, set with `PRAGMA key = "x'<hex>'"`. A non-hex key is rejected (test). This is the form to use in `src/`.

## What this proves
- Option A works on this Windows machine for a small file: the extension loads after the key, `vec0` queries work, and the WAL holds no plaintext canary.
- The positive control (option C) shows the scan does find the canary when nothing is encrypted, so the "absent" results are real.

## What this does not prove (still open)
- `vec0` shadow tables after a delete (phase 06 sweep). Vectors are binary, so no text canary was planted in them.
- KNN speed on 100k rows on this machine (phase 02 gate: p95 < 150 ms).
- The DB-file check runs in the test after a `wal_checkpoint(TRUNCATE)`; `-shm` holds no page data, so its result adds little.
- Behaviour with a large DB, after a crash, and after `VACUUM`.
- Option C with the AES-GCM sensitive tier: not built, because A passed.
- Lint: `ruff check spikes` passes. mypy not run (not in the spike environment yet).

## ADR draft (for the owner to finalise in task 0.7)
Decision: use option A. Option C stays as the documented fallback. Evidence: the table above. Revisit if a later phase finds plaintext in `vec0` shadow tables or the 100k KNN gate fails.
