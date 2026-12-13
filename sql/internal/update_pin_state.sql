-- Store the lockout state after a try (lock_level only grows until a correct PIN resets it).
update pin_state set failed_count = ?, locked_until = ?, lock_level = ?, updated_at = ?
where id = 1;
