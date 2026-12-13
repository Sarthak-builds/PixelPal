-- A re-run of OCR replaces the detections of the photo.
delete from id_detections where content_hash = ?;
