-- Image embeddings, EmbeddingGemma 2, vision budget 280 (ADR 0007, 0009; architecture.md 4.3).
-- Vectors are float32 and L2-normalised. taken_year is a vec0 metadata column so a year filter
-- runs inside the KNN. vec0 metadata allows no NULL: 0 means the year is unknown.
create virtual table vec_img_eg2_768 using vec0(
    content_hash text primary key,
    taken_year integer,
    embedding float[768] distance_metric=cosine
);
