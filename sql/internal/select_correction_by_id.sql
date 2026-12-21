-- One correction row by id (undo reads the row it reverses).
select id, op, content_hash, face_index, payload from corrections where id = ?;
