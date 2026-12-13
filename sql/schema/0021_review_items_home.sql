-- Ticket 5.7 (ADR 0018, ADR 0011 pattern). A review item of kind 'home' asks the owner to confirm
-- the proposed home. SQLite cannot change a check constraint, so the table is rebuilt (rows kept).
create table review_items_new (
    id integer primary key autoincrement,
    kind text not null check (kind in ('merge', 'low_margin', 'self', 'home')),
    dedupe_key text not null,
    payload text not null check (json_valid(payload)),
    status text not null default 'open' check (status in ('open', 'answered')),
    answer text,
    created_at text not null,
    answered_at text,
    unique (kind, dedupe_key)
);
insert into review_items_new (id, kind, dedupe_key, payload, status, answer, created_at, answered_at)
select id, kind, dedupe_key, payload, status, answer, created_at, answered_at from review_items;
drop table review_items;
alter table review_items_new rename to review_items;
create index review_items_open on review_items (status, kind);
