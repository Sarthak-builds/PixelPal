-- Undo a face-to-person link (not_this_person).
delete from face_assignments where content_hash = ? and face_index = ? and person_id = ?;
