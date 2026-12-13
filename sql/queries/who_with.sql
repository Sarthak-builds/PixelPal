-- version: 1
-- who_with: people in matching episodes, most episodes first. Merged persons and the slot person are left out.
select p.id as person_id, p.display_name as name, count(*) as episodes
from matched m
join episode_people ep on ep.episode_id = m.id
join persons p on p.id = ep.person_id
where p.merged_into is null
  and (:person_id is null or p.id <> :person_id)
group by p.id, p.display_name
order by episodes desc, p.id;
