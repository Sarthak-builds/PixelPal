select scrypt_hash, salt, scrypt_n, scrypt_r, scrypt_p, failed_count, locked_until, lock_level
from pin_state where id = 1;
