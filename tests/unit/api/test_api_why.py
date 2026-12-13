"""The why page shows the provenance tree of one fact, episode or answer. Ids only."""

from fastapi.testclient import TestClient

from pixelpal.api.state import AppState
from pixelpal.perception.id_docs import verhoeff_valid

HASH = "a" * 64
NOW = "2026-12-13T12:00:00Z"
GAP_TEXT = "Gap: no source recorded"


def make_valid_aadhaar(prefix11: str) -> str:
    """Append the check digit that Verhoeff accepts. Built here, never a literal number."""
    return next(prefix11 + d for d in "0123456789" if verhoeff_valid(prefix11 + d))


def link(
    state: AppState, process: str, output: tuple[str, str], inputs: list[tuple[str, str]]
) -> None:
    """One derivation step with its lineage rows, as the memory layer writes them."""

    def work(conn):  # noqa: ANN001, ANN202
        cur = conn.execute(
            "insert into derivations (process, version, params, input_hash, recorded_at_utc)"
            " values (?, '1', '{}', ?, ?)",
            (process, f"{process}-{output}", NOW),
        )
        for kind, id_ in inputs:
            conn.execute(
                "insert into lineage (output_kind, output_id, input_kind, input_id, derivation_id)"
                " values (?, ?, ?, ?, ?)",
                (*output, kind, id_, cur.lastrowid),
            )

    state.writer.submit(work).result()


def seed_fact(state: AppState, fact_id: int, derivation_id: int, extra: str = "") -> None:
    """A fact row with a confidence and a trust tier. `extra` fills text columns (tests only)."""

    def work(conn):  # noqa: ANN001, ANN202
        conn.execute(
            "insert into facts (id, fact_key, subject, predicate, object, valid_from, recorded_at,"
            " support_count, confidence, trust_tier, derivation_id)"
            " values (?, ?, ?, 'holds', ?, ?, ?, 1, 0.9, 'deterministic', ?)",
            (fact_id, f"k{extra}", f"person:{extra}", f"document:{extra}", NOW, NOW, derivation_id),
        )

    state.writer.submit(work).result()


def test_tree_shows_provenance_when_fact_has_sources(client: TestClient, state: AppState) -> None:
    link(state, "facts", ("fact", "1"), [("episode", "7")])
    link(state, "episodes", ("episode", "7"), [("photo", HASH)])
    seed_fact(state, 1, derivation_id=1)

    r = client.get("/why/fact/1")

    assert r.status_code == 200
    assert "facts" in r.text and "episodes" in r.text
    assert "deterministic" in r.text and "0.9" in r.text
    assert f'<span class="mono">{HASH[:12]}</span>' in r.text
    assert f'<span class="mono">{HASH}</span>' not in r.text


def test_gap_shown_when_id_unknown(client: TestClient) -> None:
    r = client.get("/why/fact/99")

    assert r.status_code == 200
    assert GAP_TEXT in r.text
    assert 'class="warn"' in r.text


def test_unknown_kind_gives_404(client: TestClient) -> None:
    assert client.get("/why/photo/1").status_code == 404
    assert client.get("/why/bogus/1").status_code == 404


def test_no_raw_id_number_in_tree(client: TestClient, state: AppState) -> None:
    number = make_valid_aadhaar("23456789012")
    link(state, "facts", ("fact", "1"), [("episode", "7")])
    link(state, "episodes", ("episode", "7"), [("photo", HASH)])
    seed_fact(state, 1, derivation_id=1, extra=number)

    r = client.get("/why/fact/1")

    assert r.status_code == 200
    assert number not in r.text


def test_nested_children_rendered_when_chain_is_deep(client: TestClient, state: AppState) -> None:
    link(state, "facts", ("fact", "1"), [("episode", "7")])
    link(state, "episodes", ("episode", "7"), [("photo", HASH)])

    r = client.get("/why/fact/1")

    assert r.text.count('<ul class="tree">') >= 2
    assert "episodes" in r.text
