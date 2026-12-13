-- An exemplar must be a face the person still holds.
delete from person_exemplars where not exists (
    select 1 from face_assignments a
    where a.person_id = person_exemplars.person_id
      and a.content_hash || ':' || a.face_index = person_exemplars.face_key
);
