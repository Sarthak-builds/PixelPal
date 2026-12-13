-- Params: id, start_utc, end_utc, episode_count, title, created_at_utc. A kept trip keeps its created_at_utc.
insert into trips (id, start_utc, end_utc, episode_count, title, created_at_utc)
values (?, ?, ?, ?, ?, ?)
on conflict (id) do update set
    start_utc = excluded.start_utc, end_utc = excluded.end_utc,
    episode_count = excluded.episode_count, title = excluded.title;
