from fastapi.testclient import TestClient

from pixelpal.api.state import AppState

NOW = "2026-12-14T12:00:00Z"


def _seed(state: AppState) -> None:
    def work(conn):  # noqa: ANN001, ANN202
        for n in (1, 2):
            conn.execute(
                "insert into photos (content_hash, recorded_at) values (?, ?)", (f"{n:064x}", NOW)
            )
        conn.execute(
            "insert into persons (id, display_name, visible, origin, recorded_at)"
            " values (1, 'Asha', 1, 'user', '2026-12-14T12:00:00Z')"
        )
        conn.execute(
            "insert into places (id, kind, name, trust_tier, created_at_utc)"
            " values (1, 'area', 'Cubbon Park', 'user', ?)",
            (NOW,),
        )
        conn.execute(
            "insert into episodes (id, start_utc, end_utc, photo_count, created_at_utc)"
            " values (1, ?, ?, 1, ?)",
            (NOW, NOW, NOW),
        )
        conn.execute(
            "insert into episode_photos (episode_id, content_hash, position) values (1, ?, 0)",
            (f"{1:064x}",),
        )
        conn.execute("insert into episode_people values (1, 1, 1)")
        conn.execute(
            "insert into photo_places (content_hash, score, place_id) values (?, 1.0, 1)",
            (f"{1:064x}",),
        )

    state.writer.submit(work).result()


def test_graph_json_has_nodes_and_edges_only_from_tables(
    client: TestClient, state: AppState
) -> None:
    _seed(state)
    data = client.get("/graph.json").json()
    assert {n["label"] for n in data["nodes"]} == {"Asha", "Cubbon Park"}
    assert data["edges"] == [{"source": "person:1", "target": "place:1", "weight": 1}]


def test_graph_page_shows_empty_state_when_no_edges(client: TestClient) -> None:
    assert "Nothing to show yet" in client.get("/graph").text


def test_graph_page_draws_svg_when_edges_exist(client: TestClient, state: AppState) -> None:
    _seed(state)
    assert "<svg" in client.get("/graph").text
