-- Aliases and the confirmed "self" (ADR 0011, 0013; spec 03 ticket 3.4).
-- Both are user facts, written only by corrections and rebuilt by replay.
create table person_aliases (
    person_id integer not null references persons (id),
    alias text not null,
    added_at text not null,
    primary key (person_id, alias)
);

-- is_self = 1 marks the person the owner confirmed as "me". No flag, no "me" in queries.
alter table persons add column is_self integer not null default 0 check (is_self in (0, 1));
create unique index persons_one_self on persons (is_self) where is_self = 1;
