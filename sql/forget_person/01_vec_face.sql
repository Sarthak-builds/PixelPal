-- :persons is the JSON list of person ids (the person and everyone merged into it), :keys the
-- JSON list of 'hash:index' for their faces, :pnodes the same persons as 'person:id'.
delete from vec_face_sface where face_key in (select value from json_each(:keys));
