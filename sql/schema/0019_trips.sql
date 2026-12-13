-- Trips (L2; spec 05, ticket 5.8; ADR 0018; architecture.md section 7.2 step 6).
-- Both tables are derived: every consolidation rebuilds them from episodes and the confirmed home.
-- With no confirmed home there are no rows. A trip id is kept across a rewrite when its episode
-- set overlaps the old one by Jaccard >= 0.5. Times carry their kind: UTC of first and last photo.
create table trips (
    id integer primary key autoincrement,
    start_utc text not null,
    end_utc text not null,
    episode_count integer not null check (episode_count >= 1),
    title text not null,
    created_at_utc text not null,
    trust_tier text not null default 'deterministic' check (trust_tier = 'deterministic')
);

-- Episodes of a trip. An episode is in one trip at most.
create table trip_episodes (
    trip_id integer not null references trips (id),
    episode_id integer not null references episodes (id),
    primary key (trip_id, episode_id),
    unique (episode_id)
);
