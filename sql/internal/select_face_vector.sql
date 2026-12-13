-- The vector of a clustered face, by its vec_face_sface key. No row: the face is not clustered.
select embedding from vec_face_sface where face_key = ? and clustered = 1;
