-- Forced re-cluster: only model rows go. User rows stay.
delete from face_assignments where assign_source = 'model';
