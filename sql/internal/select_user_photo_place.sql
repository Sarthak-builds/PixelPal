-- The place the owner chose for a photo, if any (a set_place row stores it for its undo).
select place_id from photo_places where content_hash = ? and source = 'user';
