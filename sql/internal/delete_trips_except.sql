-- Params: a JSON array of trip ids to keep.
delete from trips where id not in (select value from json_each(?));
