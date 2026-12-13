-- vec0 has no upsert: delete, then insert (same transaction).
delete from vec_img_eg2_768 where content_hash = ?;
