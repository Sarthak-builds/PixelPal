-- One stored face crop (a small JPEG). The route checks that the photo is not sensitive.
select crop_jpeg from faces where content_hash = ? and face_index = ?;
