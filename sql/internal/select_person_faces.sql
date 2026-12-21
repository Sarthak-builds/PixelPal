-- Faces of one person, for the picker: photo and face number. ? = person id, ? = limit.
select content_hash, face_index from face_assignments where person_id = ?
order by content_hash, face_index limit ?;
