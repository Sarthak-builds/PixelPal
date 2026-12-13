-- Text embeddings of MASKED OCR text, EmbeddingGemma 2 (ADR 0007, 0009; architecture.md 4.3).
-- Same layout as vec_img_eg2_768: float32, L2-normalised, same 768-d space as the images.
-- taken_year is a vec0 metadata column so a year filter runs inside the KNN. 0 = year unknown.
create virtual table vec_txt_eg2_768 using vec0(
    content_hash text primary key,
    taken_year integer,
    embedding float[768] distance_metric=cosine
);
