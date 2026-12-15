"""find_photos: hard filters first, then the image vectors ranked inside the filtered set.

The ranking is by meaning only (image vectors, ADR 0025). Models and SQL stay out of this file's
logic: the embedder is a Protocol and every statement lives in sql/queries/ (CLAUDE.md section 8).
"""

import json
from datetime import datetime
from typing import Literal

import numpy as np
import sqlcipher3
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict

from pixelpal.config import Settings
from pixelpal.db.sql import load_sql
from pixelpal.perception.embedder import Embedder
from pixelpal.query.fuse import RRF_K
from pixelpal.times import utc_text

Retriever = Literal["img"]
_MAX_YEAR = 9999
_WIDEN_FACTOR = 4  # how much more the index returns when a date filter removes hits


class SearchFilters(BaseModel):
    """Hard filters. `start` is inclusive and `end` is exclusive (both aware datetimes)."""

    model_config = ConfigDict(frozen=True)

    year: int | None = None
    start: datetime | None = None
    end: datetime | None = None
    taken_from_utc: str | None = None
    taken_to_utc: str | None = None
    person_ids: tuple[int, ...] = ()
    place_ids: tuple[int, ...] = ()

    def year_range(self) -> tuple[int, int]:
        """Year bounds for the vec0 index. 0 means unknown year, so it stays out of any filter."""
        if self.year is not None:
            return self.year, self.year
        low = self.start.year if self.start else 1
        high = self.end.year if self.end else _MAX_YEAR
        any_filter = self.start is not None or self.end is not None
        return (low if any_filter else 0), high


class Hit(BaseModel):
    """The image vector found the photo at `rank` (1 = best). `exact` is true for numpy scoring."""

    retriever: Retriever
    rank: int
    exact: bool = False


class SearchResult(BaseModel):
    content_hash: str
    score: float
    hits: list[Hit]


def _candidates(conn: sqlcipher3.Connection, filters: SearchFilters) -> list[str]:
    params = {
        "year": filters.year,
        "start": utc_text(filters.start) if filters.start else None,
        "end": utc_text(filters.end) if filters.end else None,
        "taken_from": filters.taken_from_utc,
        "taken_to": filters.taken_to_utc,
        "person_ids": json.dumps(filters.person_ids),
        "person_count": len(set(filters.person_ids)),
        "place_ids": json.dumps(filters.place_ids),
    }
    return [row[0] for row in conn.execute(load_sql("queries/find_photos_rrf.sql"), params)]


def _exact_ranking(
    conn: sqlcipher3.Connection,
    query_vector: NDArray[np.float32],
    candidates_json: str,
    depth: int,
) -> list[str]:
    rows = conn.execute(
        load_sql("queries/find_photos_rrf_exact_img.sql"), {"candidates": candidates_json}
    ).fetchall()
    if not rows:
        return []
    hashes = [row[0] for row in rows]
    matrix = np.stack([np.frombuffer(row[1], dtype=np.float32) for row in rows])
    # Vectors are unit length, so the dot product is the cosine similarity.
    order = np.argsort(-(matrix @ query_vector), kind="stable")[:depth]
    return [hashes[i] for i in order]


def _knn_ranking(
    conn: sqlcipher3.Connection,
    query_vector: NDArray[np.float32],
    filters: SearchFilters,
    candidates: set[str],
    depth: int,
) -> list[str]:
    year_min, year_max = filters.year_range()
    sql = load_sql("queries/find_photos_rrf_knn_img.sql")
    fetch = depth
    while True:
        params = {
            "query": query_vector.tobytes(),
            "depth": fetch,
            "year_min": year_min,
            "year_max": year_max,
        }
        rows = [row[0] for row in conn.execute(sql, params)]
        # The index filters by year only. A finer date filter is applied here, still before
        # ranking. When it removes too many rows, ask the index for more until it runs dry.
        kept = [h for h in rows if h in candidates]
        if len(kept) >= depth or len(rows) < fetch:
            return kept[:depth]
        fetch *= _WIDEN_FACTOR


def _image_ranking(
    conn: sqlcipher3.Connection,
    query_vector: NDArray[np.float32],
    filters: SearchFilters,
    candidates: list[str],
    settings: Settings,
) -> tuple[list[str], bool]:
    exact = len(candidates) <= settings.search_exact_threshold
    if exact:
        ranking = _exact_ranking(conn, query_vector, json.dumps(candidates), settings.search_depth)
        return ranking, True
    ranking = _knn_ranking(conn, query_vector, filters, set(candidates), settings.search_depth)
    return ranking, False


def find_photos(
    conn: sqlcipher3.Connection,
    embedder: Embedder,
    query: str,
    filters: SearchFilters,
    settings: Settings,
) -> list[SearchResult]:
    """Rank photos for `query`. The ranking is built inside the filtered candidate set."""
    candidates = _candidates(conn, filters)
    if not candidates:
        return []
    query_vector = embedder.embed_text([query])[0]
    ranking, exact = _image_ranking(conn, query_vector, filters, candidates, settings)
    return [
        _result(content_hash, rank, exact)
        for rank, content_hash in enumerate(ranking[: settings.search_limit], start=1)
    ]


def _result(content_hash: str, rank: int, exact: bool) -> SearchResult:
    """The score is the reciprocal rank (RRF_K damps the top ranks, as in fuse.py)."""
    hit = Hit(retriever="img", rank=rank, exact=exact)
    return SearchResult(content_hash=content_hash, score=1.0 / (RRF_K + rank), hits=[hit])
