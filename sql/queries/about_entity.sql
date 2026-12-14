-- version: 2
-- about_entity (ADR 0012, 0014, 0024): the neighbourhood of one entity, depth at most 2, by joins.
-- Set exactly one of :person_id, :place_id; the other is null. Every kind has at most
-- 20 rows, episodes at most 10. `kind_rank` and `seq` order the rows; the runner drops them from
-- the display row. Facts are current rows (expired_at is null). Documents are not described here.
with
seed_episodes as (
    select id, start_utc, photo_count, row_number() over (order by start_utc desc, id desc) as seq
    from (
        select e.id, e.start_utc, e.photo_count
        from episode_people ep
        join episodes e on e.id = ep.episode_id
        where ep.person_id = :person_id
        union
        select e.id, e.start_utc, e.photo_count
        from episodes e
        where e.id in (
            select ephoto.episode_id
            from episode_photos ephoto
            join photo_places pp on pp.content_hash = ephoto.content_hash
            where pp.place_id = :place_id
        )
        order by 2 desc, 1 desc
        limit 10
    )
),
people_ids as (
    select ep.person_id as pid, count(distinct se.id) || ' shared episodes' as detail
    from seed_episodes se
    join episode_people ep on ep.episode_id = se.id
    where ep.person_id is not :person_id
    group by ep.person_id
)
select kind, id, label, depth, detail, kind_rank, seq from (
    select 'episode' as kind, se.id as id, 'episode ' || substr(se.start_utc, 1, 10) as label,
           1 as depth, se.photo_count || ' photos' as detail, 1 as kind_rank, se.seq as seq
    from seed_episodes se
    union all
    select 'place', p.id, p.name, 1, count(distinct se.id) || ' episodes', 2,
           row_number() over (order by p.id)
    from seed_episodes se
    join episode_photos ephoto on ephoto.episode_id = se.id
    join photo_places pp on pp.content_hash = ephoto.content_hash
    join places p on p.id = pp.place_id
    where :person_id is not null
    group by p.id
    union all
    select 'person', pe.id, coalesce(pe.display_name, 'person ' || pe.id), 2, pi.detail, 3,
           row_number() over (order by pe.id)
    from people_ids pi
    join persons pe on pe.id = pi.pid
    union all
    select 'fact', f.id, f.predicate, 1, f.subject || ' ' || f.object, 5,
           row_number() over (order by f.id)
    from facts f
    where f.expired_at is null
      and substr(f.predicate, 1, 6) <> 'holds_'
      and :person_id is not null
      and (f.subject = 'person:' || :person_id or f.object = 'person:' || :person_id)
)
where seq <= 20
order by kind_rank, seq;
