-- Never an upsert: a face that has a row is never moved by the assigner.
insert into face_assignments (
    content_hash, face_index, person_id, assign_source, assign_conf, needs_review, assigned_at
) values (?, ?, ?, 'model', ?, ?, ?);
