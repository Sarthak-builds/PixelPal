---
status: accepted
---
# Storage: encryption, keys, location, hard delete

**Encryption.** Plan A: `sqlcipher3-wheels` plus `sqlite_vec.load`. Spike S1 tests it, because sqlite-vec inside SQLCipher is not verified. Only fallback: plan C (stdlib sqlite, disk encryption, AES-GCM on the sensitive tier). Plan B (custom build) is dropped: too much work on Windows. The S1 result gets its own ADR.

**Key.** A random 256-bit key held by the `keyring` library (Windows Credential Manager). `pp init` shows a recovery code once; it is never stored. No password-derived key. `keyring` is a new dependency, approved by the owner.

**Location and backup.** `%LOCALAPPDATA%\PixelPal\pixelpal.db`, set by `PP_DB_PATH`. Backup is the manual `pp backup` command (SQLite backup API, consistent snapshot). No automatic backup in the MVP.

**Hard delete.** `secure_delete=ON`, FTS5 `secure-delete`, and `VACUUM` after every hard forget. We assume vec0 and FTS5 shadow tables keep old bytes. The proof is the physical sweep: shadow tables, an explicit `-wal` and `-shm` scan, and the canary. It is tested in phase 06. `pp doctor` checks `cipher_status`.

**Performance.** The "75 ms for 100k vectors" claim is from the library author's M1. We measure vec0 on Windows before we trust it.
