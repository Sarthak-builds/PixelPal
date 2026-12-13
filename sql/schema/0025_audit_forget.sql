-- The audit log also records hard forgets (spec 06, ticket 6.13; CLAUDE.md section 10).
-- The event list is a CHECK, so the table is rebuilt with the same ids and rows, and the
-- append-only triggers come back.
create table audit_log_new (
    id integer primary key autoincrement,
    at_utc text not null,
    event text not null check (event in ('reveal', 'pin_failed', 'pin_set', 'forget')),
    route text not null,
    request_hmac text not null,
    result_count integer not null default 0,
    status text not null
);
insert into audit_log_new (id, at_utc, event, route, request_hmac, result_count, status)
    select id, at_utc, event, route, request_hmac, result_count, status from audit_log order by id;
drop table audit_log;
alter table audit_log_new rename to audit_log;
create trigger audit_log_no_update before update on audit_log begin
    select raise(abort, 'audit_log is append-only');
end;
create trigger audit_log_no_delete before delete on audit_log begin
    select raise(abort, 'audit_log is append-only');
end;
