-- Places that appear in episodes: how many episodes, the first start, and the episode ids.
select pp.place_id,
       count(distinct ep.episode_id),
       min(e.start_utc),
       group_concat(distinct ep.episode_id)
from photo_places pp
join episode_photos ep on ep.content_hash = pp.content_hash
join episodes e on e.id = ep.episode_id
where pp.place_id is not null
group by pp.place_id
order by pp.place_id;
