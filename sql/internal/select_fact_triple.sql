-- The triple of a fact by id, live or not: the owner may confirm a fact they rejected before.
select subject, predicate, object from facts where id = ?;
