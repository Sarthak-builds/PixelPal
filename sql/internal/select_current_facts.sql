-- Current = record time still open, and world time not ended at :at.
select id, subject, predicate, object, valid_from, valid_to, recorded_at, expired_at,
       support_count, confidence, trust_tier
from facts
where expired_at is null and (valid_to is null or valid_to > :at)
order by id;
