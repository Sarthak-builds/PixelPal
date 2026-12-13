delete from person_exemplars
where person_id in (select value from json_each(:persons))
   or face_key in (select value from json_each(:keys));
