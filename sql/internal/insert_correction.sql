-- Append one correction row (the table blocks update and delete).
insert into corrections (op, content_hash, face_index, payload, created_at) values (?, ?, ?, ?, ?);
