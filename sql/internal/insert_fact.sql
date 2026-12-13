insert into facts (fact_key, subject, predicate, object, valid_from, valid_to, recorded_at,
                   support_count, confidence, trust_tier, derivation_id)
values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
returning id;
