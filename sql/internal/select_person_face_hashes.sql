-- Faces assigned to the persons in :persons (JSON list): the photo and the face number.
select content_hash, face_index from face_assignments
where person_id in (select value from json_each(:persons));
