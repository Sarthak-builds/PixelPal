---
status: accepted
---
# Photo identity, time storage, reference data

**Identity.** A photo is keyed by the SHA-256 of its file bytes (stdlib `hashlib`). `files` maps paths to hashes, so one photo at two paths is one photo. A re-saved or re-compressed photo is a new photo.

**Time.** UTC text in ISO 8601 form (`2026-12-11T09:30:00Z`). Column names carry the kind: `taken_at_utc`, `valid_from`, `recorded_at`. How a photo's time was found is recorded by `time_source` (see ADR 0008, which replaced the `tz_source` idea).

**Reference data.** GeoNames and POI data live in a separate read-only file, attached at run time, not encrypted. It holds no personal data. We can replace it without a migration.
