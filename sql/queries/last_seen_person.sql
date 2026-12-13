-- version: 1
-- last_seen_person: the latest matching episode.
select m.id as episode_id, m.start_utc, m.end_utc, pl.name as place_name
from matched m
left join places pl on pl.id = m.place_id
order by m.start_utc desc, m.id desc
limit 1;
