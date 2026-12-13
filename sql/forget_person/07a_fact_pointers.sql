-- Facts about the person (as subject or object) go with it.
update facts set superseded_by = null where superseded_by in (
    select id from facts
    where subject in (select value from json_each(:pnodes))
       or object in (select value from json_each(:pnodes)));
