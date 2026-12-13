-- A face stands for one person only: drop it from every exemplar set.
delete from person_exemplars where face_key = ?;
