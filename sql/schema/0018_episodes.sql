-- Episodes (L2; spec 05, ticket 5.5; ADR 0011, 0018; architecture.md section 7.2).
-- All three tables are derived: every consolidation re-segments the camera photos and rewrites them.
-- Nothing here is an observation. An episode id is kept across a rewrite when the photo set
-- overlaps the old one by Jaccard >= 0.5, so facts and corrections can point at it later.
-- Times carry their kind: start_utc and end_utc are the UTC times of the first and last photo.
create table episodes (
    id integer primary key autoincrement,
    start_utc text not null,
    end_utc text not null,
    photo_count integer not null check (photo_count >= 1),
    trust_tier text not null default 'deterministic' check (trust_tier = 'deterministic'),
    created_at_utc text not null
);

-- Photos of an episode, in time order. position starts at 0. A photo is in one episode at most.
create table episode_photos (
    episode_id integer not null references episodes (id),
    content_hash text not null references photos (content_hash),
    position integer not null check (position >= 0),
    primary key (episode_id, content_hash),
    unique (episode_id, position),
    unique (content_hash)
);

-- Visible persons with at least one assigned face in the episode. face_count counts those faces.
create table episode_people (
    episode_id integer not null references episodes (id),
    person_id integer not null references persons (id),
    face_count integer not null check (face_count >= 1),
    primary key (episode_id, person_id)
);
create index episode_people_by_person on episode_people (person_id);
