-- One stored face crop (a small JPEG).
select crop_jpeg from faces where content_hash = ? and face_index = ?;
