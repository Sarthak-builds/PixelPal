-- find_photos retriever: FTS5 unicode61 (whole words and prefixes) over masked OCR text.
-- :candidates is a JSON array of content hashes. rank = bm25, best first.
select p.content_hash
from fts_photo_text f
join photo_text p on p.id = f.rowid
where fts_photo_text match :match
  and p.content_hash in (select value from json_each(:candidates))
order by f.rank
limit :depth;
