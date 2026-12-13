-- Persons not merged away, with counts only. ? = 1 includes hidden persons.
select
    p.id, p.display_name, p.visible, p.is_self,
    (select count(*) from face_assignments a where a.person_id = p.id),
    (select count(*) from person_aliases l where l.person_id = p.id)
from persons p
where p.merged_into is null and (? = 1 or p.visible = 1)
order by p.id;
