delete from facts
where subject in (select value from json_each(:pnodes))
   or object in (select value from json_each(:pnodes));
