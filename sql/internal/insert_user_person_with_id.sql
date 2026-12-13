-- Replay: bring back a user person under the id the correction names.
insert or ignore into persons (id, visible, origin, recorded_at) values (?, 1, 'user', ?);
