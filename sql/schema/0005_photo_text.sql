-- OCR text of a photo, MASKED ONLY. Raw ID numbers never reach this column (CLAUDE.md §10).
-- `id` is an explicit integer key: FTS5 external content needs a rowid that VACUUM keeps.
create table photo_text (
    id integer primary key,
    content_hash text not null unique references photos (content_hash),
    text_masked text not null,
    language text not null,
    engine text not null,
    model_id text not null,
    recorded_at text not null
);
