-- One detection per photo. A re-run replaces it.
insert into doc_detections (content_hash, doc_type, confidence, masked_number, number_hmac, signals, recorded_at)
values (?, ?, ?, ?, ?, ?, ?)
on conflict (content_hash) do update set
    doc_type = excluded.doc_type, confidence = excluded.confidence,
    masked_number = excluded.masked_number, number_hmac = excluded.number_hmac,
    signals = excluded.signals, recorded_at = excluded.recorded_at;
