-- Spec 05, ticket 5.1 (ADR 0018). GPS and camera tags from EXIF. All nullable: a photo may have
-- none. The exact point lives only in this encrypted file; it is never logged or printed.
alter table photos add column gps_lat real check (gps_lat between -90 and 90);
alter table photos add column gps_lon real check (gps_lon between -180 and 180);
alter table photos add column camera_make text;
alter table photos add column camera_model text;
