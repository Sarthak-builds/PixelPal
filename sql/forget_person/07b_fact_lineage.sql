delete from lineage where output_kind = 'fact' and output_id in (
    select cast(id as text) from facts
    where subject in (select value from json_each(:pnodes))
       or object in (select value from json_each(:pnodes)));
