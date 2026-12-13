-- Every face of one person with its vector, in a fixed order.
select a.content_hash || ':' || a.face_index, v.embedding
from face_assignments a
join vec_face_sface v on v.face_key = a.content_hash || ':' || a.face_index
where a.person_id = ?
order by a.content_hash, a.face_index;
