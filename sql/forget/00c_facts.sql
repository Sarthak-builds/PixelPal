delete from facts where id in (select value from json_each(:facts));
