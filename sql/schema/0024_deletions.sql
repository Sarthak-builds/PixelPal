-- Tombstones of hard forgets (ADR 0013; spec 06, ticket 6.11). A row holds a keyed HMAC, never the
-- value it blocks, so the forgotten photo, face set, or document cannot be read back from here.
-- A tombstone stops the same bytes (or the same card number) from coming into the DB again.
create table deletions (
    id integer primary key autoincrement,
    kind text not null check (kind in ('photo', 'faces', 'document')),
    key_hmac text not null,
    deleted_at_utc text not null,
    unique (kind, key_hmac)
);
