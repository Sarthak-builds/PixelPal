-- The newest owner answer for a triple. The log is the state: reject blocks; confirm and a
-- new owner statement lift.
select op from corrections
where op in ('confirm_fact', 'reject_fact', 'state_fact')
  and json_extract(payload, '$.subject') = :subject
  and json_extract(payload, '$.predicate') = :predicate
  and json_extract(payload, '$.object') = :object
order by id desc
limit 1;
