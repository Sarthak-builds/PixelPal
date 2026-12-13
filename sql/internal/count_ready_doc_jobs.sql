-- Pending `docs` jobs whose photo has stored text and an image vector. A job that waits needs no model.
select count(*) from jobs join photo_text using (content_hash)
where jobs.stage = ? and jobs.model_id = ? and jobs.status = 'pending'
  and exists (select 1 from vec_img_eg2_768 where vec_img_eg2_768.content_hash = jobs.content_hash);
