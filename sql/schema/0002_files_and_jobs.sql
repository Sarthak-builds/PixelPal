-- Where each photo lives on disk. A photo (by content hash) can have several files.
-- status is `missing` when the file is gone; the photo row stays (ADR 0010).
create table files (
    path text primary key,
    content_hash text not null references photos (content_hash),
    size_bytes integer not null,
    mtime_ns integer not null,
    status text not null check (status in ('present', 'missing')),
    first_seen_at_utc text not null,
    last_seen_at_utc text not null
);
create index files_by_hash on files (content_hash);

-- One row per (photo, stage, model). The key makes enqueueing twice a no-op (ADR 0007, 0010).
create table jobs (
    content_hash text not null references photos (content_hash),
    stage text not null,
    model_id text not null,
    status text not null check (status in ('pending', 'running', 'done', 'failed')),
    attempts integer not null default 0,
    updated_at_utc text not null,
    primary key (content_hash, stage, model_id)
);
