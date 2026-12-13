-- Params: a JSON array of episode ids to keep.
delete from episodes where id not in (select value from json_each(?));
