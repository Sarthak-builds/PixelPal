-- A live fact has not been expired (record time still open).
select id from facts where fact_key = ? and expired_at is null;
