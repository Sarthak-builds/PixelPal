-- Document detections (L0) and document entities (L1). MASKED ONLY (CLAUDE.md section 10): no raw
-- number, name, date of birth or address in any column. `signals` is a JSON list of rule names.
-- A photo with no document signal has no row here: the finished `docs` job says it was checked.
create table doc_detections (
    content_hash text primary key references photos (content_hash),
    doc_type text not null check (doc_type in ('aadhaar', 'passport', 'pan', 'driving_licence', 'other')),
    confidence real not null,
    masked_number text,
    number_hmac text,
    signals text not null,
    recorded_at text not null
);

-- One entity per (doc_type, number_hmac): front and back of one card share it. A detection with no
-- number has no entity. Derived data: the `docs` stage rebuilds the links, orphans are deleted.
create table documents (
    id integer primary key autoincrement,
    doc_type text not null check (doc_type in ('aadhaar', 'passport', 'pan', 'driving_licence')),
    number_hmac text not null,
    masked_number text not null,
    recorded_at text not null,
    unique (doc_type, number_hmac)
);

create table document_photos (
    document_id integer not null references documents (id),
    content_hash text not null references photos (content_hash),
    primary key (document_id, content_hash)
);
create index document_photos_by_photo on document_photos (content_hash);
