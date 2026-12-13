-- A place derived from 2 or more episodes (ADR 0018). Trust tier 'deterministic'.
insert into places (kind, poi_key, name, category, locality, trust_tier, created_at_utc)
values (?, ?, ?, ?, ?, 'deterministic', ?);
