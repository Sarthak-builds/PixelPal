-- Newer corrections on the same target (undo is allowed only when none exist).
-- :ops is a JSON list of ops; a null filter means "any".
select count(*) from corrections
where id > :id
  and op in (select value from json_each(:ops))
  and (:hash is null or content_hash = :hash)
  and (:face is null or face_index = :face)
  and (:person is null or json_extract(payload, '$.person_id') = :person)
  and (:alias is null or json_extract(payload, '$.alias') = :alias);
