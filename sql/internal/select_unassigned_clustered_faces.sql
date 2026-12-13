-- Clustered faces with no assignment row: new faces and faces deferred by an earlier call.
select f.content_hash, f.face_index
from faces f
left join face_assignments a
    on a.content_hash = f.content_hash and a.face_index = f.face_index
where f.clustered = 1 and a.content_hash is null
order by f.content_hash, f.face_index;
