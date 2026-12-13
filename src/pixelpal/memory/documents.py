"""Document entities (L1): one per (doc_type, number_hmac), linked to the photos that show it.

Only masked numbers and keyed HMACs are stored (CLAUDE.md section 10). A detection with no number
has no entity. These functions run inside a writer job: the caller owns the transaction.
"""

from dataclasses import dataclass
from pathlib import Path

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


@dataclass(frozen=True)
class DocumentSummary:
    """A document entity as the CLI shows it: masked number and a photo count, nothing else."""

    id: int
    doc_type: str
    masked_number: str
    photos: int


@dataclass(frozen=True)
class DocumentDetail:
    summary: DocumentSummary
    texts: list[tuple[str, str | None]]  # (content_hash, masked OCR text of that photo)


def list_documents(conn: sqlcipher3.Connection) -> list[DocumentSummary]:
    rows = conn.execute(load_sql("internal/select_documents_summary.sql")).fetchall()
    return [DocumentSummary(int(r[0]), r[1], r[2], int(r[3])) for r in rows]


def get_document(conn: sqlcipher3.Connection, document_id: int) -> DocumentDetail | None:
    row = conn.execute(load_sql("internal/select_document_summary.sql"), (document_id,)).fetchone()
    if row is None:
        return None
    texts = conn.execute(load_sql("internal/select_document_photo_texts.sql"), (document_id,))
    return DocumentDetail(
        DocumentSummary(int(row[0]), row[1], row[2], int(row[3])),
        [(r[0], r[1]) for r in texts.fetchall()],
    )


def present_file(conn: sqlcipher3.Connection, document_id: int) -> Path | None:
    """The original file to open for a reveal. The path never leaves the caller's process."""
    row = conn.execute(load_sql("internal/select_document_present_file.sql"), (document_id,))
    found = row.fetchone()
    return None if found is None else Path(found[0])
