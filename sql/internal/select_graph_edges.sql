-- Person to place edges for the graph view: how many episodes a person and a place share.
-- Names and counts only; no coordinates, no ids of photos. Parameter: edge limit.
select pe.person_id, pl.id, count(distinct pe.episode_id) as shared
from episode_people pe
join episode_photos ep on ep.episode_id = pe.episode_id
join photo_places pp on pp.content_hash = ep.content_hash
join places pl on pl.id = pp.place_id
join persons ps on ps.id = pe.person_id and ps.visible = 1
group by pe.person_id, pl.id
order by shared desc, pe.person_id, pl.id
limit ?;
