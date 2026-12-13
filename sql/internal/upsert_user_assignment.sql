-- A user row replaces any row of the face: the owner's word beats the model.
insert into face_assignments (
    content_hash, face_index, person_id, assign_source, assign_conf, needs_review, assigned_at
) values (?, ?, ?, 'user', null, 0, ?)
on conflict (content_hash, face_index) do update set
    person_id = excluded.person_id,
    assign_source = 'user',
    assign_conf = null,
    needs_review = 0,
    assigned_at = excluded.assigned_at;
