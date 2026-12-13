-- Persons not merged away, with their face count. Visible ones only when ? = 1.
select p.id, count(a.person_id)
from persons p
left join face_assignments a on a.person_id = p.id
where p.merged_into is null and (? = 0 or p.visible = 1)
group by p.id
order by p.id;
