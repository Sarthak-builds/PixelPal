delete from person_aliases where person_id in (select value from json_each(:persons));
