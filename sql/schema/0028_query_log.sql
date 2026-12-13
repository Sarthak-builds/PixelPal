-- One row per query (ADR 0020; spec 07, ticket 7.11). It holds a keyed HMAC of the normalized
-- query, never the query text, names, or matched words. Slot ids and timings are for tests and
-- tuning, not for reading a query back. Append-only, like audit_log.
create table query_log (
    id integer primary key autoincrement,
    at_utc text not null,
    query_hmac text not null,
    intent text not null,
    slot_ids text not null check (json_valid(slot_ids)),
    timings_ms text not null check (json_valid(timings_ms)),
    result_count integer not null
);
create trigger query_log_no_update before update on query_log begin
    select raise(abort, 'query_log is append-only');
end;
create trigger query_log_no_delete before delete on query_log begin
    select raise(abort, 'query_log is append-only');
end;
