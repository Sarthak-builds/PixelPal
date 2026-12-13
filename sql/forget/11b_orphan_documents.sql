-- A document entity with no photo left is gone too: its number HMAC must not outlive its photos.
delete from documents where id not in (select document_id from document_photos);
