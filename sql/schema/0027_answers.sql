-- Answers given by the query pipeline (spec 07, ticket 7.10; ADR 0014).
-- Holds ids only, never the query text or names. `id` is the provenance id of an answer.
create table answers (
    id integer primary key autoincrement,
    at_utc text not null,
    intent text not null,
    episode_ids text not null check (json_valid(episode_ids)),
    fact_ids text not null check (json_valid(fact_ids)),
    photo_ids text not null check (json_valid(photo_ids))
);
