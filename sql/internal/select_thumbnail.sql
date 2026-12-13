-- The stored thumbnail of a photo, whether it is already the blurred one, and its size.
select jpeg, blurred, size_px from thumbnails where content_hash = ?;
