insert into deletions (kind, key_hmac, deleted_at_utc) values (?, ?, ?)
on conflict (kind, key_hmac) do nothing;
