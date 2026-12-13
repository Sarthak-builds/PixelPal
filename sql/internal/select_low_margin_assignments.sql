select content_hash, face_index, person_id, assign_conf
from face_assignments
where needs_review = 1 and assign_source = 'model'
order by content_hash, face_index;
