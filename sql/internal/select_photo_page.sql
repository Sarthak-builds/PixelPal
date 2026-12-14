-- One page of the library, newest first. Parameters: :limit, :offset.
select content_hash from photos order by taken_at_utc desc, content_hash limit :limit offset :offset;
