select path from files
where content_hash = ? and status = 'present'
order by last_seen_at_utc desc, path
limit 1;
