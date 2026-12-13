-- Corrections to replay, in id order.
select id, op, content_hash, face_index, payload from corrections where id > ? order by id;
