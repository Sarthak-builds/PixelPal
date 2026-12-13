-- version: 1
-- where_was_i: places of matching episodes, most episodes first.
select pl.id as place_id, pl.name as place_name, pl.locality, count(*) as episodes
from matched m
join places pl on pl.id = m.place_id
group by pl.id, pl.name, pl.locality
order by episodes desc, pl.id;
