-- Example faces of each person for the People page: the best-quality faces first. Faces from
-- photos that look like ID documents are left out (sensitive). Parameter :n = faces per person.
select person_id, content_hash, face_index
from (
    select fa.person_id, f.content_hash, f.face_index,
           row_number() over (
               partition by fa.person_id order by f.quality desc, f.content_hash, f.face_index
           ) as rn
    from face_assignments fa
    join faces f on f.content_hash = fa.content_hash and f.face_index = fa.face_index
    where not exists (select 1 from doc_detections d where d.content_hash = f.content_hash)
)
where rn <= :n
order by person_id, rn;
