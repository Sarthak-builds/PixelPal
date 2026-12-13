-- Refresh a derived place under its id. A user row is never matched.
update places set name = ?2, category = ?3, locality = ?4
where id = ?1 and trust_tier != 'user';
