-- The newest owner place correction of a photo (set_place or clear_place).
select id, op, content_hash, face_index, payload from corrections
where content_hash = ? and op in ('set_place', 'clear_place') order by id desc limit 1;
