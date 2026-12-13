-- The original file of the first photo of a document that still exists on disk.
select f.path
from document_photos dp
join files f on f.content_hash = dp.content_hash
where dp.document_id = ? and f.status = 'present'
order by f.path
limit 1;
