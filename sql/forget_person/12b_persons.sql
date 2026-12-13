delete from persons where id in (select value from json_each(:persons));
