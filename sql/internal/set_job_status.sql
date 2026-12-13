update jobs set status = ?, attempts = ?, updated_at_utc = ?
where content_hash = ? and stage = ? and model_id = ?;
