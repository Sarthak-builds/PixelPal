-- Faces of a merged person go to the target. A merge is a user act, so the rows become user rows.
update face_assignments set person_id = ?, assign_source = 'user' where person_id = ?;
