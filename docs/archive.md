# Archive: documents and text

Removed from the main line by ADR 0025 (owner decision, 2026-12-14).

## What was removed
- **Documents:** ID detection, document types, ID numbers, masking, number HMAC tags, document entities, the `pp docs` and `pp doc` commands, and forget for documents.
- **Text reading (OCR):** text reading of photos, stored photo text, search by words inside photos, the text embedding of photo text, and the `ocr` extra.
- **PIN and sensitive photos:** the PIN, reveal, blurred "sensitive" photos, the PIN step of the setup wizard, and `pp pin`.

## Why
A real run on the owner's gallery showed that document detection made false cards. A checksum alone matched phone and payment numbers. Text and documents were not the goal of the app.

## What stays
Faces, people, places, events and time, facts, image embedding, query embedding (search by meaning), forget for photos and people, corrections, review, the setup wizard, and the web UI.

## How to restore
Tag `archive/documents-and-text-v1` holds the full code, tests, ADRs and migrations of phases 00 to 13. Branch `archive/documents-and-text` holds the same work.

```
git switch -c restore-docs archive/documents-and-text-v1
```

# Archive: photo product

Removed from the main line by ADR 0026 (owner decision, 2026-12-24). The file memory replaces it.

## What is removed (phase 16)
Faces, people groups, places, episodes, trips, camera data (EXIF), thumbnails, photo ingest, the question parser and its query intents (English and Hinglish), all photo pages, the setup wizard and its `config.toml`, the photo evaluation, and the commands `scan`, `index`, `consolidate`, `ask`, `people`, `review`, `correct`, `places`, `episodes`, `explain`, `forget`, `facts`. Later phases build file versions of some of these. Migration 0031 drops the photo tables. The list above under "What stays" no longer applies.

The new code uses its own database (`memory.db`), keyring accounts and backup names. It does not touch the photo database.

## How to restore
Tag `archive/photo-people-core-v1` holds the photo product as merged by PR #33. Restore with:

```
git switch -c restore-photos archive/photo-people-core-v1
```
