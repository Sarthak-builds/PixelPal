-- Gazetteer source for slot extraction (ADR 0020): live persons with their names and aliases.
select p.id, p.display_name as name
from persons p
where p.merged_into is null
  and p.display_name is not null
  and trim(p.display_name) <> ''
union all
select a.person_id as id, a.alias as name
from person_aliases a
join persons p on p.id = a.person_id
where p.merged_into is null
  and trim(a.alias) <> ''
