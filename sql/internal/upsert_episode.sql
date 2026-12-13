-- Params: id, start_utc, end_utc, photo_count, created_at_utc. A kept episode keeps its created_at_utc.
insert into episodes (id, start_utc, end_utc, photo_count, created_at_utc)
values (?, ?, ?, ?, ?)
on conflict (id) do update set
    start_utc = excluded.start_utc, end_utc = excluded.end_utc, photo_count = excluded.photo_count;
