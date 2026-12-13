-- Set or replace the PIN hash. A new PIN clears the lockout state.
insert into pin_state (id, scrypt_hash, salt, scrypt_n, scrypt_r, scrypt_p, updated_at)
values (1, ?, ?, ?, ?, ?, ?)
on conflict (id) do update set
    scrypt_hash = excluded.scrypt_hash, salt = excluded.salt, scrypt_n = excluded.scrypt_n,
    scrypt_r = excluded.scrypt_r, scrypt_p = excluded.scrypt_p, failed_count = 0,
    locked_until = null, lock_level = 0, updated_at = excluded.updated_at;
