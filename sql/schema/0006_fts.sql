-- Two FTS5 indexes over photo_text.text_masked (ADR 0005). External content: the index
-- holds no copy of the text. Triggers keep both indexes in step with the content table.
create virtual table fts_photo_text using fts5(
    text_masked, content = 'photo_text', content_rowid = 'id', tokenize = 'unicode61'
);
create virtual table fts_photo_text_trigram using fts5(
    text_masked, content = 'photo_text', content_rowid = 'id', tokenize = 'trigram'
);

-- Hard forget must not leave old bytes in the index (ADR 0005).
insert into fts_photo_text (fts_photo_text, rank) values ('secure-delete', 1);
insert into fts_photo_text_trigram (fts_photo_text_trigram, rank) values ('secure-delete', 1);

create trigger photo_text_after_insert after insert on photo_text begin
    insert into fts_photo_text (rowid, text_masked) values (new.id, new.text_masked);
    insert into fts_photo_text_trigram (rowid, text_masked) values (new.id, new.text_masked);
end;

create trigger photo_text_after_delete after delete on photo_text begin
    insert into fts_photo_text (fts_photo_text, rowid, text_masked)
        values ('delete', old.id, old.text_masked);
    insert into fts_photo_text_trigram (fts_photo_text_trigram, rowid, text_masked)
        values ('delete', old.id, old.text_masked);
end;

create trigger photo_text_after_update after update on photo_text begin
    insert into fts_photo_text (fts_photo_text, rowid, text_masked)
        values ('delete', old.id, old.text_masked);
    insert into fts_photo_text_trigram (fts_photo_text_trigram, rowid, text_masked)
        values ('delete', old.id, old.text_masked);
    insert into fts_photo_text (rowid, text_masked) values (new.id, new.text_masked);
    insert into fts_photo_text_trigram (rowid, text_masked) values (new.id, new.text_masked);
end;
