"""find_photos: hard filters first, then three retrievers over the filtered set, fused by RRF.

Retrievers (architecture.md section 8): FTS5 (unicode61 + trigram), image vectors, and vectors
of masked OCR text. The query text is embedded once. Models and SQL stay out of this file's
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
from pixelpal.query.fuse import RRF_K, rrf
from pixelpal.times import utc_text

Retriever = Literal["fts", "img", "txt"]
_ORDER: tuple[Retriever, ...] = ("fts", "img", "txt")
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
    """One retriever found the photo at `rank` (1 = best). `exact` is true for numpy scoring."""

    retriever: Retriever
    rank: int
    exact: bool = False


class SearchResult(BaseModel):
    content_hash: str
    score: float
    hits: list[Hit]


def fts_match(query: str, min_length: int) -> str | None:
    """Turn free text into an FTS5 MATCH string: quoted words joined by OR. None if empty.

    Quoting keeps FTS5 operators in user text (AND, NEAR, *, :) from being read as syntax.
    """
    words = [w.replace('"', '""') for w in query.split() if len(w) >= min_length]
    return " OR ".join(f'"{w}"' for w in words) if words else None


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


def _fts_ranking(
    conn: sqlcipher3.Connection, query: str, candidates_json: str, depth: int
) -> list[str]:
    unicode_hits: list[str] = []
    trigram_hits: list[str] = []
    # trigram indexes 3-character windows, so shorter words can never match there.
    for name, min_length, out in (
        ("unicode", 1, unicode_hits),
        ("trigram", 3, trigram_hits),
    ):
        match = fts_match(query, min_length)
        if match is None:
            continue
        sql = load_sql(f"queries/find_photos_rrf_fts_{name}.sql")
        params = {"match": match, "candidates": candidates_json, "depth": depth}
        out.extend(row[0] for row in conn.execute(sql, params))
    return rrf([unicode_hits, trigram_hits])[:depth]


def _exact_ranking(
    conn: sqlcipher3.Connection,
    kind: str,
    query_vector: NDArray[np.float32],
    candidates_json: str,
    depth: int,
) -> list[str]:
    rows = conn.execute(
        load_sql(f"queries/find_photos_rrf_exact_{kind}.sql"), {"candidates": candidates_json}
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
    kind: str,
    query_vector: NDArray[np.float32],
    filters: SearchFilters,
    candidates: set[str],
    depth: int,
) -> list[str]:
    year_min, year_max = filters.year_range()
    sql = load_sql(f"queries/find_photos_rrf_knn_{kind}.sql")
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
        # fusion. When it removes too many rows, ask the index for more until it runs dry.
        kept = [h for h in rows if h in candidates]
        if len(kept) >= depth or len(rows) < fetch:
            return kept[:depth]
        fetch *= _WIDEN_FACTOR


def _vector_ranking(
    conn: sqlcipher3.Connection,
    kind: str,
    query_vector: NDArray[np.float32],
    filters: SearchFilters,
    candidates: list[str],
    settings: Settings,
) -> tuple[list[str], bool]:
    exact = len(candidates) <= settings.search_exact_threshold
    if exact:
        ranking = _exact_ranking(
            conn, kind, query_vector, json.dumps(candidates), settings.search_depth
        )
        return ranking, True
    ranking = _knn_ranking(
        conn, kind, query_vector, filters, set(candidates), settings.search_depth
    )
    return ranking, False


def find_photos(
    conn: sqlcipher3.Connection,
    embedder: Embedder,
    query: str,
    filters: SearchFilters,
    settings: Settings,
) -> list[SearchResult]:
    """Rank photos for `query`. Every ranking is built inside the filtered candidate set."""
    candidates = _candidates(conn, filters)
    if not candidates:
        return []
    query_vector = embedder.embed_text([query])[0]
    fts = _fts_ranking(conn, query, json.dumps(candidates), settings.search_depth)
    img, img_exact = _vector_ranking(conn, "img", query_vector, filters, candidates, settings)
    txt, txt_exact = _vector_ranking(conn, "txt", query_vector, filters, candidates, settings)
    rankings = {"fts": fts, "img": img, "txt": txt}
    fused = rrf([rankings[r] for r in _ORDER], weights=settings.search_rrf_weights)
    exact = {"fts": False, "img": img_exact, "txt": txt_exact}
    return [_result(h, rankings, exact, settings) for h in fused[: settings.search_limit]]


def _result(
    content_hash: str,
    rankings: dict[str, list[str]],
    exact: dict[str, bool],
    settings: Settings,
) -> SearchResult:
    hits: list[Hit] = []
    score = 0.0
    for name, weight in zip(_ORDER, settings.search_rrf_weights, strict=True):
        if content_hash in rankings[name]:
            rank = rankings[name].index(content_hash) + 1
            score += weight / (RRF_K + rank)
            hits.append(Hit(retriever=name, rank=rank, exact=exact[name]))
    return SearchResult(content_hash=content_hash, score=score, hits=hits)
