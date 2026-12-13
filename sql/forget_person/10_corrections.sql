delete from corrections
where content_hash || ':' || face_index in (select value from json_each(:keys))
   or json_extract(payload, '$.person_id') in (select value from json_each(:persons))
   or json_extract(payload, '$.source') in (select value from json_each(:persons))
   or json_extract(payload, '$.target') in (select value from json_each(:persons))
   or json_extract(payload, '$.new_person_id') in (select value from json_each(:persons));
