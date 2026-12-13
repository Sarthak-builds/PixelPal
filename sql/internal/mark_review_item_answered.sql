-- Close an open item. A second call on the same item changes nothing.
update review_items set status = 'answered', answer = ?, answered_at = ?
where id = ? and status = 'open';
