-- Live relation facts for slot extraction (ADR 0020): subject person:<id>, object relation:<name>.
select subject, object
from facts
where predicate = 'relation_to_self'
  and expired_at is null
  and object like 'relation:%'
