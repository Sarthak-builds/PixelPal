-- File rows hold the owner's paths, so they go with the photo.
delete from files where content_hash = :h;
