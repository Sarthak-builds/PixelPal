-- Episodes with their centroid (mean GPS of their photos) and most common locality.
-- Columns: id, start_utc, end_utc, lat, lon, locality. lat and lon are null without GPS.
select e.id, e.start_utc, e.end_utc,
       (select avg(p.gps_lat) from episode_photos ep
          join photos p on p.content_hash = ep.content_hash where ep.episode_id = e.id),
       (select avg(p.gps_lon) from episode_photos ep
          join photos p on p.content_hash = ep.content_hash where ep.episode_id = e.id),
       (select pp.locality from episode_photos ep
          join photo_places pp on pp.content_hash = ep.content_hash
         where ep.episode_id = e.id and pp.locality is not null
         group by pp.locality order by count(*) desc, pp.locality limit 1)
from episodes e
order by e.start_utc, e.id;
