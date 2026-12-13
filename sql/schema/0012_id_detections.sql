-- One row per ID number found in a photo's OCR text. MASKED ONLY (CLAUDE.md §10): the masked
-- number and a keyed HMAC, never the raw number. The HMAC lets two photos of one card be matched.
create table id_detections (
    content_hash text not null references photos (content_hash),
    kind text not null,
    masked_number text not null,
    number_hmac text not null,
    recorded_at text not null,
    primary key (content_hash, kind, number_hmac)
);
