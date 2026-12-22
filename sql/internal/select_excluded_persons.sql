-- Persons the owner said this face is not (corrections op 'not_this_person'),
-- unless a later 'allow_person' row for the same pair lifted the block (undo).
select distinct json_extract(c.payload, '$.person_id')
from corrections c
where c.op = 'not_this_person' and c.content_hash = ? and c.face_index = ?
  and not exists (
      select 1 from corrections u
      where u.op = 'allow_person'
        and u.content_hash = c.content_hash and u.face_index = c.face_index
        and json_extract(u.payload, '$.person_id') = json_extract(c.payload, '$.person_id')
        and u.id > c.id
  );
