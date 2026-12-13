-- What we believed at :known_at about world time :valid_at. A row expired after :known_at was
-- still open then, so the world-time end that expiry set does not count.
with known as (
    select id, subject, predicate, object, valid_from, recorded_at, expired_at,
           support_count, confidence, trust_tier,
           case when expired_at > :known_at then null else valid_to end as valid_to_then,
           valid_to
    from facts
    where recorded_at <= :known_at and (expired_at is null or expired_at > :known_at)
)
select id, subject, predicate, object, valid_from, valid_to, recorded_at, expired_at,
       support_count, confidence, trust_tier
from known
where valid_to_then is null or valid_to_then > :valid_at
order by id;
