-- Tombstone: the person stays, merged_into points to the target.
update persons set merged_into = ? where id = ? and merged_into is null;
