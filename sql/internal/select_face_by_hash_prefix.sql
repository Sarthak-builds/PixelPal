-- Faces of one index whose content_hash starts with the prefix. At most 2 rows: enough to see a clash.
select content_hash, face_index from faces
where content_hash like ? || '%' and face_index = ?
limit 2;
