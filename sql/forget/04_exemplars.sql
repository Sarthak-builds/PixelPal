delete from person_exemplars where face_key in (
    select content_hash || ':' || face_index from faces where content_hash = :h);
