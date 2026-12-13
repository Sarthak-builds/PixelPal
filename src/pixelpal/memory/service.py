"""The memory service. Search only for now: reads, never writes (CLAUDE.md section 8).

Returns photo ids (`content_hash`) with provenance: which retriever found each photo, at which
rank. It never returns paths or OCR text.
"""

import sqlcipher3

from pixelpal.config import Settings
from pixelpal.perception.embedder import Embedder
from pixelpal.query.find_photos import SearchFilters, SearchResult, find_photos


def search_photos(
    conn: sqlcipher3.Connection,
    embedder: Embedder,
    query: str,
    filters: SearchFilters,
    settings: Settings | None = None,
) -> list[SearchResult]:
    """Photos that answer `query`, best first, inside the hard filters."""
    return find_photos(conn, embedder, query, filters, settings or Settings())
