-- Open review items, oldest first. ? = limit (-1 for all).
select id, kind, payload from review_items where status = 'open' order by id limit ?;
