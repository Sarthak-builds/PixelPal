-- Derived facts still in force whose lineage never reaches a photo (ADR 0013: coverage 100%).
-- Owner facts (trust tier 'user') come from a statement, not from photos, so they are out.
with recursive reach (fact_id, kind, id) as (
    select f.id, l.input_kind, l.input_id
    from facts f
    join lineage l on l.output_kind = 'fact' and l.output_id = cast(f.id as text)
    union
    select r.fact_id, l.input_kind, l.input_id
    from reach r
    join lineage l on l.output_kind = r.kind and l.output_id = r.id
)
select f.id from facts f
where f.trust_tier != 'user' and f.expired_at is null
  and not exists (select 1 from reach r where r.fact_id = f.id and r.kind = 'photo')
order by f.id;
