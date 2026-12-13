delete from faces where content_hash || ':' || face_index in (select value from json_each(:keys));
