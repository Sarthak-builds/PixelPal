-- The owner's name wins: the row becomes a user place, so a rebuild keeps it.
update places set name = ?, trust_tier = 'user' where id = ?;
