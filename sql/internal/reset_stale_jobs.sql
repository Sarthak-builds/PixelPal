update jobs set status = 'pending', updated_at_utc = ?
where status = 'running' and updated_at_utc < ?;
