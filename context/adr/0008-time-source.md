---
status: accepted
---
# Time source per photo

Time resolution order: (1) EXIF `DateTimeOriginal` with `OffsetTimeOriginal`; (2) EXIF time with offset from GPS UTC; (3) EXIF time in the home timezone (`Asia/Kolkata`, from config); (4) filename pattern (`IMG-YYYYMMDD-WA####`, `IMG_YYYYMMDD_HHMMSS`, `Screenshot_…`); (5) file mtime.

Each photo stores `taken_at_utc`, `time_source`, and a confidence. WhatsApp filename dates have confidence ≤ 0.4.

This replaces the `tz_source` column in ADR 0006. `time_source` records the same fact and more, so one column is enough.
