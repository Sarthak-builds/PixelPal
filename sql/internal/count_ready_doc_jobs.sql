-- Pending `docs` jobs whose photo has stored text. A job without text waits and needs no model.
select count(*) from jobs join photo_text using (content_hash)
where jobs.stage = ? and jobs.model_id = ? and jobs.status = 'pending';
