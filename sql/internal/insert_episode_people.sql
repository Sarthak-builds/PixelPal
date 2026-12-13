-- Derive episode_people from face assignments of visible, not merged persons.
insert into episode_people (episode_id, person_id, face_count)
select ep.episode_id, fa.person_id, count(*)
from episode_photos ep
join face_assignments fa on fa.content_hash = ep.content_hash
join persons pe on pe.id = fa.person_id and pe.visible = 1 and pe.merged_into is null
group by ep.episode_id, fa.person_id;
