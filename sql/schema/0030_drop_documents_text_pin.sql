-- People core (ADR 0025): documents, OCR text, text vectors and the PIN are removed.
-- Applied migrations are never edited, so this one drops what they made. The code no longer
-- reads or writes any of these tables. The archive tag `archive/documents-and-text-v1` keeps the
-- old code and the old schema history.
drop trigger if exists photo_text_after_insert;
drop trigger if exists photo_text_after_update;
drop trigger if exists photo_text_after_delete;
drop table if exists fts_photo_text;
drop table if exists fts_photo_text_trigram;
drop table if exists vec_txt_eg2_768;
drop table if exists photo_text;
drop table if exists document_photos;
drop table if exists doc_detections;
drop table if exists documents;
drop table if exists id_detections;
drop table if exists pin_state;
delete from jobs where stage in ('ocr', 'docs', 'embed_txt');
alter table thumbnails drop column blurred;
