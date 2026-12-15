-- The stored thumbnail of a photo and its size.
select jpeg, size_px from thumbnails where content_hash = ?;
