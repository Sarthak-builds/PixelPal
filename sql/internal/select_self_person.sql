-- The person the owner confirmed as "me" (persons.is_self). At most one row.
select id from persons where is_self = 1;
