-- A place the owner made or chose. A null id takes the next id; replay passes the id kept in the
-- correction row, so the place comes back under the same id. Never dropped by a rebuild.
insert or ignore into places (id, kind, poi_key, name, category, trust_tier, created_at_utc)
values (?, ?, ?, ?, ?, 'user', ?);
