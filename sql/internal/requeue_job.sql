-- Add a pending job, or put an existing job (done, failed, running) back to pending.
-- The job key (content_hash, stage, model_id) stays the same (ADR 0010).
insert into jobs (content_hash, stage, model_id, status, attempts, updated_at_utc)
values (?, ?, ?, 'pending', 0, ?)
on conflict (content_hash, stage, model_id) do update set
    status = 'pending', attempts = 0, updated_at_utc = excluded.updated_at_utc;
