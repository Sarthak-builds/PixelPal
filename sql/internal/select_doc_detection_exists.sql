-- A photo with a document detection is in the sensitive tier.
select 1 from doc_detections where content_hash = ?;
