-- A photo that is no longer a document loses its detection.
delete from doc_detections where content_hash = ?;
