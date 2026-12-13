-- The live person (not merged away) a face belongs to.
select a.person_id
from face_assignments a
join persons p on p.id = a.person_id
where a.content_hash = ? and a.face_index = ? and p.merged_into is null;
