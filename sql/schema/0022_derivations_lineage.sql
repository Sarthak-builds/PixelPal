-- Derivations and lineage (ADR 0013; architecture.md section 4.2; spec 06, ticket 6.1).
-- One derivations row per step run, not per output row. The same (process, version, input_hash)
-- is never recorded twice, so a re-run with unchanged input writes nothing.
create table derivations (
    id integer primary key autoincrement,
    process text not null,
    version text not null,
    params text not null,
    input_hash text not null,
    recorded_at_utc text not null,
    unique (process, version, input_hash)
);

-- Links one output row (L1-L4) to each input row it came from. Kinds are free text so each
-- layer can name its own rows.
create table lineage (
    id integer primary key autoincrement,
    output_kind text not null,
    output_id text not null,
    input_kind text not null,
    input_id text not null,
    derivation_id integer not null references derivations (id),
    unique (output_kind, output_id, input_kind, input_id, derivation_id)
);
create index lineage_by_output on lineage (output_kind, output_id);
create index lineage_by_input on lineage (input_kind, input_id);
