-- version: 1
-- episode_first_photos: the first photo (position 0) of each matching episode.
select m.id as episode_id, ep.content_hash
from matched m
join episode_photos ep on ep.episode_id = m.id and ep.position = 0
order by m.start_utc, m.id;
