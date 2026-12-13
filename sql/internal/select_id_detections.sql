-- The masked number detections of a photo (OCR stage output).
select kind, masked_number, number_hmac from id_detections where content_hash = ?;
