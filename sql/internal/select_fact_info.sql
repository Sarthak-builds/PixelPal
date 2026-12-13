-- Confidence and trust tier of one fact, for the why tree. Parameterised.
select confidence, trust_tier from facts where id = ?;
