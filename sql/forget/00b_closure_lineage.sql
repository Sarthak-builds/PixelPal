-- :nodes is the JSON list of 'kind:id' for every output in the closure.
delete from lineage where output_kind || ':' || output_id in (select value from json_each(:nodes));
