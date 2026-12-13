-- find_photos retriever (img vectors), small candidate set: read the candidates' vectors so
-- numpy can score them exactly (brute-force cosine). Used at or below the config threshold.
select content_hash, embedding
from vec_img_eg2_768
where content_hash in (select value from json_each(:candidates));
