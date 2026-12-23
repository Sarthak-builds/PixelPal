-- The file memory replaces the photo product (ADR 0026; spec 16, ticket 16.5).
-- Kept: files, jobs, corrections, derivations, lineage, facts, deletions, audit_log.
-- `if exists` keeps a schema folder with a gap (a test case) working.

-- 1. files and jobs pointed at photos: rebuild them without that reference.
create table files_new (
    path text primary key,
    content_hash text not null,
    size_bytes integer not null,
    mtime_ns integer not null,
    status text not null check (status in ('present', 'missing')),
    first_seen_at_utc text not null,
    last_seen_at_utc text not null
);
insert into files_new select * from files;
drop table files;
alter table files_new rename to files;
create index files_by_hash on files (content_hash);

create table jobs_new (
    content_hash text not null,
    stage text not null,
    model_id text not null,
    status text not null check (status in ('pending', 'running', 'done', 'failed')),
    attempts integer not null default 0,
    updated_at_utc text not null,
    primary key (content_hash, stage, model_id)
);
insert into jobs_new select * from jobs;
drop table jobs;
alter table jobs_new rename to jobs;

-- 2. corrections loses its face column. The log stays append-only, with the same ids.
create table corrections_new (
    id integer primary key autoincrement,
    op text not null,
    content_hash text,
    payload text not null check (json_valid(payload)),
    created_at text not null
);
insert into corrections_new (id, op, content_hash, payload, created_at)
    select id, op, content_hash, payload, created_at from corrections order by id;
drop table corrections;
alter table corrections_new rename to corrections;
create trigger corrections_no_update before update on corrections begin
    select raise(abort, 'corrections are append-only');
end;
create trigger corrections_no_delete before delete on corrections begin
    select raise(abort, 'corrections are append-only');
end;

-- 3. A tombstone can now name a file.
create table deletions_new (
    id integer primary key autoincrement,
    kind text not null check (kind in ('photo', 'faces', 'document', 'file')),
    key_hmac text not null,
    deleted_at_utc text not null,
    unique (kind, key_hmac)
);
insert into deletions_new select * from deletions;
drop table deletions;
alter table deletions_new rename to deletions;

-- 4. Photo tables. Children come before parents, because foreign keys are on.
drop table if exists trip_episodes;
drop table if exists trips;
drop table if exists episode_people;
drop table if exists episode_photos;
drop table if exists episodes;
drop table if exists photo_places;
drop table if exists places;
drop table if exists place_candidates;
drop table if exists face_assignments;
drop table if exists person_exemplars;
drop table if exists person_aliases;
drop table if exists persons;
drop table if exists faces;
drop table if exists vec_face_sface;
drop table if exists review_items;
drop table if exists thumbnails;
drop table if exists vec_img_eg2_768;
drop table if exists sessions;
drop table if exists answers;
drop table if exists query_log;
drop table if exists vec_txt_fact;
drop table if exists fact_text_state;
drop table if exists photos;
