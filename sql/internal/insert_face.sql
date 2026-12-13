insert into faces (
    content_hash, face_index, bbox_x, bbox_y, bbox_w, bbox_h, yunet_score, size_px, quality,
    clustered, crop_jpeg, recorded_at, model_id
) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
