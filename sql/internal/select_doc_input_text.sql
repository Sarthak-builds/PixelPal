-- The masked OCR text of a photo, only when its image vector also exists. The `docs` stage waits
-- for both signals, so the image signal is never silently skipped.
select text_masked from photo_text
where content_hash = ?
  and exists (select 1 from vec_img_eg2_768 where vec_img_eg2_768.content_hash = photo_text.content_hash);
