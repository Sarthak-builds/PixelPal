-- Sensitive tier (spec 04, ticket 4.4). A photo is sensitive when it has a doc_detections row, so
-- that fact is derived, not stored. `blurred` says which thumbnail the row holds: 1 = the blurred
-- one (the sharp one is not kept), 0 = the sharp one. Without it a re-run could blur twice.
alter table thumbnails add column blurred integer not null default 0 check (blurred in (0, 1));
