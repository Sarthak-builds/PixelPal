-- Trust tiers of the live facts that carry this triple.
select trust_tier from facts
where subject = :subject and predicate = :predicate and object = :object and expired_at is null;
