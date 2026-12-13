delete from episodes where id in (select value from json_each(:eps));
