-- A document entity is (doc_type, number_hmac). Seen again: no new row.
insert or ignore into documents (doc_type, number_hmac, masked_number, recorded_at)
values (?, ?, ?, ?);
