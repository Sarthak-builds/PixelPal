-- The image vector of a photo, or no row when `embed_img` has not run.
select embedding from vec_img_eg2_768 where content_hash = ?;
