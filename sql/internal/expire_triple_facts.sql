-- The owner says "never true": end record time for every live fact with this triple.
update facts
set expired_at = :now
where subject = :subject and predicate = :predicate and object = :object and expired_at is null;
