-- Places (spec 05, ticket 5.3; ADR 0018). Coordinates are NOT copied here: they stay in `photos`.
-- `poi_key` is the OSM key from the reference file (for example node/123). It is stable when the
-- reference file is rebuilt. The reference file's sequential id is never stored.

-- L0: the best POIs near a photo, best first. Rebuilt by the `places` stage.
create table place_candidates (
    content_hash text not null references photos (content_hash),
    rank integer not null check (rank >= 1),
    poi_key text not null,
    name text not null,
    category text not null,
    distance_m real not null,
    score real not null,
    primary key (content_hash, rank)
);

-- L1: a place the owner can name and query. Rows appear only after 2 or more episodes there, or
-- when the owner names one (ticket 5.8). Empty until then. A row with trust_tier 'user' survives
-- a rebuild.
create table places (
    id integer primary key autoincrement,
    kind text not null check (kind in ('poi', 'area')),
    poi_key text unique,
    name text not null,
    category text,
    locality text,
    trust_tier text not null check (trust_tier in ('user', 'deterministic', 'model')),
    created_at_utc text not null
);

-- Derived: the place chosen for a photo. A separate table, not columns on `photos`: `photos` holds
-- observations, and this row is rebuilt or dropped without touching them. A photo with no GPS, or
-- with nothing near, has no row. `poi_key` is null when only the locality was chosen. `place_id`
-- stays null until a `places` row exists for it.
create table photo_places (
    content_hash text primary key references photos (content_hash),
    poi_key text,
    locality text,
    score real not null,
    place_id integer references places (id)
);
create index photo_places_by_poi on photo_places (poi_key);
