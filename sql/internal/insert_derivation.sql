-- Record one step run. Writes nothing when the same process, version and input hash exist.
insert into derivations (process, version, params, input_hash, recorded_at_utc)
values (?, ?, ?, ?, ?)
on conflict (process, version, input_hash) do nothing
returning id;
