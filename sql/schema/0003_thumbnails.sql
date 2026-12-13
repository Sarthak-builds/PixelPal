-- 256 px JPEG thumbnails, made without EXIF, kept inside the encrypted database (ADR 0007).
create table thumbnails (
    content_hash text primary key references photos (content_hash),
    size_px integer not null,
    jpeg blob not null,
    recorded_at text not null
);
