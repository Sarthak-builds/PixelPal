-- Facts (ADR 0013; architecture.md section 7.4; spec 06, ticket 6.3).
-- Two timelines: world time (valid_from, valid_to) and record time (recorded_at, expired_at).
-- A fact is never edited in place. Exception: the same fact_key on a live row raises
-- support_count and extends valid_to. Subject and object are "kind:id" text, never an ID number.
create table facts (
    id integer primary key autoincrement,
    fact_key text not null,
    subject text not null,
    predicate text not null,
    object text not null,
    valid_from text not null,
    valid_to text,
    recorded_at text not null,
    expired_at text,
    superseded_by integer references facts (id),
    support_count integer not null check (support_count >= 1),
    confidence real not null check (confidence between 0 and 1),
    trust_tier text not null check (trust_tier in ('user', 'deterministic', 'model')),
    -- Null for facts the owner states (no derivation step made them).
    derivation_id integer references derivations (id)
);
create index facts_by_key on facts (fact_key);
create index facts_by_subject on facts (subject, predicate);
