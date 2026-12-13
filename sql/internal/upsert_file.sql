insert into files (
    path, content_hash, size_bytes, mtime_ns, status, first_seen_at_utc, last_seen_at_utc
) values (?, ?, ?, ?, 'present', ?, ?)
on conflict (path) do update set
    content_hash = excluded.content_hash,
    size_bytes = excluded.size_bytes,
    mtime_ns = excluded.mtime_ns,
    status = 'present',
    last_seen_at_utc = excluded.last_seen_at_utc;
