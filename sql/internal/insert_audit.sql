-- Append one audit row (the table blocks update and delete).
insert into audit_log (at_utc, event, route, request_hmac, result_count, status)
values (?, ?, ?, ?, ?, ?);
