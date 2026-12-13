-- Faces found in photos: observations (L0) from YuNet and SFace (ADR 0009, 0011).
-- A face is named by (content_hash, face_index), never by an auto-made id. A small face is stored
-- but clustered = 0, so the assigner skips it. The crop is a 112 px JPEG made without EXIF; hard
-- forget deletes it (architecture.md section 9).
create table faces (
    content_hash text not null references photos (content_hash),
    face_index integer not null,
    bbox_x integer not null,
    bbox_y integer not null,
    bbox_w integer not null,
    bbox_h integer not null,
    yunet_score real not null,
    size_px integer not null,
    quality real not null,
    clustered integer not null check (clustered in (0, 1)),
    crop_jpeg blob not null,
    recorded_at text not null,
    model_id text not null,
    primary key (content_hash, face_index)
);

-- SFace vectors: 128 floats (measured by the integration test), float32, L2-normalised. vec0 allows
-- one text key, so face_key is '<content_hash>:<face_index>'. clustered is a metadata column so a
-- KNN can skip small faces.
create virtual table vec_face_sface using vec0(
    face_key text primary key,
    clustered integer,
    embedding float[128] distance_metric=cosine
);
