-- Persons the owner said this face is not (corrections op 'not_this_person').
select distinct json_extract(payload, '$.person_id')
from corrections
where op = 'not_this_person' and content_hash = ? and face_index = ?;
