-- The assignment row of a face, if any (model or user).
select person_id from face_assignments where content_hash = ? and face_index = ?;
