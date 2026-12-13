-- People (L1) and corrections (ADR 0011, 0013; architecture.md sections 5, 7.1, 7.7).
-- A person is derived data, except a person the owner makes (origin = 'user'): a rebuild keeps it.
-- A merge never deletes a person: it sets merged_into (a tombstone). A new person is hidden until
-- it holds 3 faces.
create table persons (
    id integer primary key autoincrement,
    display_name text,
    visible integer not null default 0 check (visible in (0, 1)),
    origin text not null check (origin in ('model', 'user')),
    merged_into integer references persons (id),
    recorded_at text not null
);

-- Up to 20 faces per person that stand for them in a match. face_key is the vec_face_sface key.
-- A sibling of faces, not a column: the face stage deletes and re-inserts faces on a re-run.
create table person_exemplars (
    person_id integer not null references persons (id),
    face_key text not null,
    added_at text not null,
    primary key (person_id, face_key)
);

-- Which person a face belongs to. One row per face. The assigner only inserts rows for faces with
-- no row yet, so a row with assign_source = 'user' is never moved by a re-cluster. No foreign key
-- to faces: a face re-run must not fail on it, and the key stays valid (content_hash, face_index).
-- assign_conf = best score minus second-best score. needs_review = 1 marks a low-margin
-- assignment for the review queue (the queue table comes later).
create table face_assignments (
    content_hash text not null,
    face_index integer not null,
    person_id integer not null references persons (id),
    assign_source text not null check (assign_source in ('model', 'user')),
    assign_conf real,
    needs_review integer not null default 0 check (needs_review in (0, 1)),
    assigned_at text not null,
    primary key (content_hash, face_index)
);
create index face_assignments_person on face_assignments (person_id);

-- Append-only log of owner corrections. Targets are stable L0 keys (content_hash, face_index),
-- never auto-made ids; ids of persons go in the payload. Undo is a new row.
create table corrections (
    id integer primary key autoincrement,
    op text not null,
    content_hash text,
    face_index integer,
    payload text not null check (json_valid(payload)),
    created_at text not null,
    check ((content_hash is null) = (face_index is null))
);
create trigger corrections_no_update before update on corrections begin
    select raise(abort, 'corrections are append-only');
end;
create trigger corrections_no_delete before delete on corrections begin
    select raise(abort, 'corrections are append-only');
end;
