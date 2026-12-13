insert or ignore into jobs (content_hash, stage, model_id, status, attempts, updated_at_utc)
values (?, ?, ?, 'pending', 0, ?);
