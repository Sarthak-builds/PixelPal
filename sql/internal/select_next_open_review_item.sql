-- The first open item with an id above ?. Used so a skipped item does not come back at once.
select id, kind, payload from review_items where status = 'open' and id > ? order by id limit 1;
