-- PIN and audit log (ADR 0015; spec 04, ticket 4.3).
-- pin_state holds one row: the scrypt hash and salt of the PIN and its lockout state. The PIN
-- itself is never stored. The lock state lives here because the CLI process ends after each command.
create table pin_state (
    id integer primary key check (id = 1),
    scrypt_hash blob not null,
    salt blob not null,
    scrypt_n integer not null,
    scrypt_r integer not null,
    scrypt_p integer not null,
    failed_count integer not null default 0,
    locked_until text,
    lock_level integer not null default 0,
    updated_at text not null
);

-- Append-only log of reveals, failed PIN tries and PIN changes. It never holds query text, photo
-- content or names: the request is kept only as a keyed HMAC.
create table audit_log (
    id integer primary key autoincrement,
    at_utc text not null,
    event text not null check (event in ('reveal', 'pin_failed', 'pin_set')),
    route text not null,
    request_hmac text not null,
    result_count integer not null default 0,
    status text not null
);
create trigger audit_log_no_update before update on audit_log begin
    select raise(abort, 'audit_log is append-only');
end;
create trigger audit_log_no_delete before delete on audit_log begin
    select raise(abort, 'audit_log is append-only');
end;
