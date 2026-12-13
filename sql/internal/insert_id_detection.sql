-- Same number twice in one photo gives one row.
insert or ignore into id_detections (content_hash, kind, masked_number, number_hmac, recorded_at)
values (?, ?, ?, ?, ?);
