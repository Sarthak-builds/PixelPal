-- The masked OCR text of a photo, or no row when OCR stored none.
select text_masked from photo_text where content_hash = ?;
