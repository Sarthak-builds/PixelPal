-- Idempotent: the same (kind, dedupe_key) is queued once.
insert or ignore into review_items (kind, dedupe_key, payload, created_at) values (?, ?, ?, ?);
