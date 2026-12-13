-- Drop the link of one face to its person, whatever its source. Used when a re-run removes the face.
delete from face_assignments where content_hash = ? and face_index = ?;
