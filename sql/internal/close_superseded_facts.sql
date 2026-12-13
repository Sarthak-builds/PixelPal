-- A new object for a `one` predicate ends the older live facts of the same subject: world time
-- closes where the new fact starts, record time closes now.
update facts
set valid_to = :valid_from, expired_at = :now, superseded_by = :new_id
where subject = :subject
  and predicate = :predicate
  and id != :new_id
  and expired_at is null;
