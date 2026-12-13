-- Every table, shadow tables of vec0 and FTS5 included.
select name from sqlite_master where type = 'table' order by name;
