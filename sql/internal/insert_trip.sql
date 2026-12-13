-- Params: start_utc, end_utc, episode_count, title, created_at_utc.
insert into trips (start_utc, end_utc, episode_count, title, created_at_utc)
values (?, ?, ?, ?, ?);
