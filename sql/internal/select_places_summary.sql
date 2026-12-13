-- One row per place: episodes and photos that use it. No coordinates. Parameter: row limit.
select p.id, p.name, p.kind,
       count(distinct ep.episode_id),
       count(distinct pp.content_hash)
from places p
left join photo_places pp on pp.place_id = p.id
left join episode_photos ep on ep.content_hash = pp.content_hash
group by p.id
order by p.id
limit ?;
