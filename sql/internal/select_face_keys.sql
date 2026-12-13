-- The vec_face_sface keys of the faces already stored for a photo.
select content_hash || ':' || face_index from faces where content_hash = ?;
