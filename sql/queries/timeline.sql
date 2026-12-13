-- version: 1
-- timeline: matching episodes, oldest first, at most 50.
select m.id as episode_id, m.start_utc, m.end_utc, m.photo_count, pl.name as place_name
from matched m
left join places pl on pl.id = m.place_id
order by m.start_utc, m.id
limit 50;
