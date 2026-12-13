-- One row per episode, newest first. The place is the most common place name among its photos
-- (a named place, else the locality). No coordinates. Parameter: row limit.
select e.id, e.start_utc, e.end_utc, e.photo_count,
       (select coalesce(pl.name, pp.locality)
          from episode_photos ep
          join photo_places pp on pp.content_hash = ep.content_hash
          left join places pl on pl.id = pp.place_id
         where ep.episode_id = e.id and coalesce(pl.name, pp.locality) is not null
         group by coalesce(pl.name, pp.locality)
         order by count(*) desc, coalesce(pl.name, pp.locality)
         limit 1),
       (select count(*) from episode_people epp where epp.episode_id = e.id)
from episodes e
order by e.start_utc desc, e.id desc
limit ?;
