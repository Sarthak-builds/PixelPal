-- Place corrections (spec 05, ticket 5.9; ADR 0013). 0018 and 0019 are reserved for episodes and
-- trips.
-- 1. A correction can now point at a photo alone: `face_index` may be null while `content_hash`
--    is set (set_place, clear_place). Before, both were null or both set. The log is rebuilt
--    with the same ids; the append-only triggers come back.
-- 2. `photo_places.source` says who chose the row. A 'user' row is written back by replay after
--    the `places` stage rewrites the derived rows.
create table corrections_new (
    id integer primary key autoincrement,
    op text not null,
    content_hash text,
    face_index integer,
    payload text not null check (json_valid(payload)),
    created_at text not null,
    check (face_index is null or content_hash is not null)
);
insert into corrections_new (id, op, content_hash, face_index, payload, created_at)
    select id, op, content_hash, face_index, payload, created_at from corrections order by id;
drop table corrections;
alter table corrections_new rename to corrections;
create trigger corrections_no_update before update on corrections begin
    select raise(abort, 'corrections are append-only');
end;
create trigger corrections_no_delete before delete on corrections begin
    select raise(abort, 'corrections are append-only');
end;

alter table photo_places add column source text not null default 'derived'
    check (source in ('derived', 'user'));
