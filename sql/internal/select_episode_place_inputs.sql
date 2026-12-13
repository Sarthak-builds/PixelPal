-- The chosen place of each episode photo, in episode order. Columns: episode_id, poi_key, locality.
select ep.episode_id, pp.poi_key, pp.locality
from episode_photos ep
join photo_places pp on pp.content_hash = ep.content_hash
order by ep.episode_id, ep.position;
