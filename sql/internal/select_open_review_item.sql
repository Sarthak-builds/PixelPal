-- One open item by id. ? = item id. No row when the item is answered or unknown.
select id, kind, payload from review_items where id = ? and status = 'open';
