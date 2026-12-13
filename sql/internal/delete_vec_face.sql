-- vec0 has no upsert: delete, then insert (same transaction).
delete from vec_face_sface where face_key = ?;
