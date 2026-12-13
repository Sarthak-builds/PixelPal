-- The exemplar vectors of one person.
select v.embedding
from person_exemplars e
join vec_face_sface v on v.face_key = e.face_key
where e.person_id = ?;
