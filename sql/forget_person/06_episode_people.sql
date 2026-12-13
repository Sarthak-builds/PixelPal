delete from episode_people where person_id in (select value from json_each(:persons));
