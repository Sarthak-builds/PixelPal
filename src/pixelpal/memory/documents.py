"""Document entities (L1): one per (doc_type, number_hmac), linked to the photos that show it.

Only masked numbers and keyed HMACs are stored (CLAUDE.md section 10). A detection with no number
has no entity. These functions run inside a writer job: the caller owns the transaction.
"""

import sqlcipher3

from pixelpal.db.sql import load_sql


def link_photo(
    conn: sqlcipher3.Connection,
    content_hash: str,
    doc_type: str,
    masked_number: str,
    number_hmac: str,
    stamp: str,
) -> int:
    """Link the photo to the entity of its document, making the entity if new. Returns its id."""
    conn.execute(
        load_sql("internal/insert_document.sql"), (doc_type, number_hmac, masked_number, stamp)
    )
    row = conn.execute(
        load_sql("internal/select_document_id.sql"), (doc_type, number_hmac)
    ).fetchone()
    document_id = int(row[0])
    conn.execute(load_sql("internal/insert_document_photo.sql"), (document_id, content_hash))
    return document_id


def unlink_photo(conn: sqlcipher3.Connection, content_hash: str) -> None:
    """Remove the photo from every document. An entity left with no photo is deleted."""
    conn.execute(load_sql("internal/delete_document_photos_of_photo.sql"), (content_hash,))
    conn.execute(load_sql("internal/delete_orphan_documents.sql"))
