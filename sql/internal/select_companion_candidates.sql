-- People who appear in episodes, other than the owner: how many episodes, on how many days.
-- The episode ids come back too, so the fact can link to its evidence.
select ep.person_id,
       count(distinct ep.episode_id),
       count(distinct substr(e.start_utc, 1, 10)),
       min(e.start_utc),
       group_concat(distinct ep.episode_id)
from episode_people ep
join episodes e on e.id = ep.episode_id
join persons p on p.id = ep.person_id
where ep.person_id != :self and p.merged_into is null
group by ep.person_id
order by ep.person_id;
