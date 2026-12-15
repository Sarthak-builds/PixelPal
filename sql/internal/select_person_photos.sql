-- The photos a person appears in, newest first. Parameters: :person_id, :limit, :offset.
select p.content_hash
from photos p
where p.content_hash in (select content_hash from face_assignments where person_id = :person_id)
order by p.taken_at_utc desc, p.content_hash
limit :limit offset :offset;
