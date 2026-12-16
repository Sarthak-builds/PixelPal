-- version: 1
-- count_photos: number of photos, not episodes. Filters: :person_id, :start (inclusive),
-- :end (exclusive); null means no filter. A photo counts once, even with two faces of the person.
select count(*) as count
from photos p
where (:start is null or p.taken_at_utc >= :start)
  and (:end is null or p.taken_at_utc < :end)
  and (:person_id is null or exists (
          select 1 from face_assignments f
          where f.content_hash = p.content_hash and f.person_id = :person_id));
