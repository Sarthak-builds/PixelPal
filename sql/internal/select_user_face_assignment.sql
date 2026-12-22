-- The person the owner assigned a face to, if any (an assign_face row stores it for its undo).
select person_id from face_assignments
where content_hash = ? and face_index = ? and assign_source = 'user';
