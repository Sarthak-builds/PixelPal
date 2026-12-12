---
status: accepted
---
# Ingestion: discovery, jobs, workers

**Discovery.** No file watcher in the MVP (no `watchdog` dependency). `pp index` scans the configured folders. A file is processed only when its size and mtime stay unchanged for 8 s. Syncthing temp files are ignored. A watcher can come later if scans are slow.

**Sources are read-only.** PixelPal never writes, moves, renames, or deletes files in source folders. Phone sync is one-way (Syncthing-Fork send-only, or `adb pull` in development). Accepted types: JPEG, HEIC, PNG, WebP. Video is a non-goal.

**File changes.** Same hash at a new path: update `files`, no new work. An edited file has a new hash, so it is a new photo; the old one stays until the owner forgets it. A file missing from disk is marked `missing`. Only the owner's forget command deletes a photo or its derived data.

**Jobs.** One `jobs` row per `(content_hash, stage, model_id)`. Status: `pending`, `running`, `done`, `failed`. A row stuck in `running` over 10 min resets to `pending`. After 3 failed attempts it stays `failed`. An error stores the error type and stage only: no file path, no OCR text. A crash is safe because results are idempotent (ADR 0007).

**Stages.** `exif → thumb → embed_img → faces → ocr (gated) → docs → places → embed_txt → index_fts`. `docs` and `places` are empty slots until phases 04 and 05. Each stage lists the stages it needs.

**Worker loop.** One worker goes stage by stage over all pending photos: load a model once, take a batch of 32, one Writer transaction per batch, then unload. This fits 4 GB VRAM (ADR 0007). File reading and hashing use async I/O. Blocking model calls run in worker threads.

**Progress and logs.** `pp index` shows a progress count per stage. JSON logs record only `content_hash`, stage, and timing. Never file paths or file names.

**`pp doctor`.** Checks: extension loading, `vec_version()`, SQLite ≥ 3.41, FTS5 with trigram, `cipher_status`, CUDA and bf16 flags, `pillow-heif` version, model file hashes, source folders readable, enough free disk space.
