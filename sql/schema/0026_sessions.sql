-- One implicit query session per database (spec 07, ticket 7.6; ADR 0014, ADR 0020).
-- Holds slot kind and id only, never the matched words, and result ids. No query text.
-- An intent is inherited for 30 minutes; rows are purged after 7 days.
create table sessions (
    id integer primary key autoincrement,
    at_utc text not null,
    intent text not null,
    slots text not null check (json_valid(slots)),
    result_ids text not null check (json_valid(result_ids))
);
