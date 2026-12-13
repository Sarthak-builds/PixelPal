-- Earliest photo time among the photos in :hashes (a JSON list).
select min(taken_at_utc) from photos where content_hash in (select value from json_each(:hashes));
