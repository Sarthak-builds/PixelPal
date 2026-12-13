-- The FTS tables follow through the photo_text delete trigger.
delete from photo_text where content_hash = :h;
