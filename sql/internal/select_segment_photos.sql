-- Camera photos with a trusted time (ADR 0011) and the place chosen for each (ADR 0018).
-- Columns: content_hash, taken_at_utc, gps_lat, gps_lon, time_source, place_key, locality_key.
select p.content_hash, p.taken_at_utc, p.gps_lat, p.gps_lon, p.time_source,
       pp.poi_key, pp.locality
from photos p
left join photo_places pp on pp.content_hash = p.content_hash
where p.taken_at_utc is not null
  and p.time_source in ('exif_offset', 'exif_gps', 'exif_home_tz')
  and (coalesce(trim(p.camera_make), '') != '' or coalesce(trim(p.camera_model), '') != '')
order by p.taken_at_utc, p.content_hash;
