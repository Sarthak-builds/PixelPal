delete from vec_face_sface where face_key in (
    select content_hash || ':' || face_index from faces where content_hash = :h);
