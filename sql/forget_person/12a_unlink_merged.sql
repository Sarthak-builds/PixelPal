update persons set merged_into = null where merged_into in (select value from json_each(:persons));
