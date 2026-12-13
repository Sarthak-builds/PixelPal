delete from face_assignments where person_id in (select value from json_each(:persons));
