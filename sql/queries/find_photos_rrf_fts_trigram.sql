-- find_photos retriever: FTS5 trigram (substrings of 3 or more characters).
select p.content_hash
from fts_photo_text_trigram f
join photo_text p on p.id = f.rowid
where fts_photo_text_trigram match :match
  and p.content_hash in (select value from json_each(:candidates))
order by f.rank
limit :depth;
