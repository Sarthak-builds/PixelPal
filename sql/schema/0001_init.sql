-- One row per distinct photo, keyed by the SHA-256 of its file bytes (ADR 0006).
-- Time values carry their kind: taken_at_utc is UTC text (ISO 8601); time_source says how
-- it was found and time_confidence says how far to trust it (ADR 0008).
create table photos (
    content_hash text primary key,
    taken_at_utc text,
    time_source text,
    time_confidence real check (time_confidence between 0 and 1),
    recorded_at text not null
);
