-- Fold the WAL into the main file and cut it to zero bytes.
pragma wal_checkpoint(TRUNCATE);
