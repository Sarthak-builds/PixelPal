select content_hash, stage, model_id, attempts from jobs
where stage = ? and model_id = ? and status = 'pending' and content_hash > ?
order by content_hash
limit ?;
