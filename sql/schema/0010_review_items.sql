-- Review queue (ADR 0011; architecture.md section 7.1). The consolidation pass queues items; the
-- owner answers them (ticket 3.5). Nothing here changes a person by itself.
-- dedupe_key names the subject of an item ('3:7' for a merge pair, '<hash>:<index>' for a face,
-- 'self'). One row per (kind, dedupe_key), also after it is answered: a "no" is not asked twice.
create table review_items (
    id integer primary key autoincrement,
    kind text not null check (kind in ('merge', 'low_margin', 'self')),
    dedupe_key text not null,
    payload text not null check (json_valid(payload)),
    status text not null default 'open' check (status in ('open', 'answered')),
    answer text,
    created_at text not null,
    answered_at text,
    unique (kind, dedupe_key)
);
create index review_items_open on review_items (status, kind);
