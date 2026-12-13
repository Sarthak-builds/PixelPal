-- The photo has no readable text any more: drop the stored text (the FTS triggers follow).
delete from photo_text where content_hash = ?;
