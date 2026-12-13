-- Retract: "was true, not now". World time ends at :at; record time stays open, so the
-- "as known" read still shows the fact. Only owner facts; a closed fact keeps its earlier end.
update facts
set valid_to = :at
where subject = :subject and predicate = :predicate and object = :object
  and trust_tier = 'user' and expired_at is null and (valid_to is null or valid_to > :at);
