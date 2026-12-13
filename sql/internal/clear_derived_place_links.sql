-- Unlink derived photo places before they are linked again. The owner's rows keep their link.
update photo_places set place_id = null where source = 'derived' and place_id is not null;
