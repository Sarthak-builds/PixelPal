insert or ignore into person_exemplars (person_id, face_key, added_at)
select ?, face_key, added_at from person_exemplars where person_id = ?;
