-- An update, not `insert or replace`: a replace would skip the FTS delete trigger.
insert into photo_text (content_hash, text_masked, language, engine, model_id, recorded_at)
values (?, ?, ?, ?, ?, ?)
on conflict (content_hash) do update set
    text_masked = excluded.text_masked,
    language = excluded.language,
    engine = excluded.engine,
    model_id = excluded.model_id,
    recorded_at = excluded.recorded_at;
