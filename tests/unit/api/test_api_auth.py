from fastapi.testclient import TestClient

from pixelpal.api.app import create_app
from pixelpal.api.state import AppState


def test_cookie_set_and_token_gone_when_url_token_valid(state: AppState, anon: TestClient) -> None:
    token = state.new_launch_token()
    r = anon.get(f"/auth?token={token}", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert token not in r.headers["location"]


def test_token_refused_when_used_twice(state: AppState, anon: TestClient) -> None:
    token = state.new_launch_token()
    anon.get(f"/auth?token={token}", follow_redirects=False)
    again = TestClient(create_app(state), base_url="http://127.0.0.1:8000")
    assert again.get(f"/auth?token={token}", follow_redirects=False).status_code == 401


def test_request_rejected_when_host_is_not_loopback(state: AppState) -> None:
    c = TestClient(create_app(state), base_url="http://evil.example:8000")
    assert c.get(f"/auth?token={state.new_launch_token()}").status_code == 400


def test_request_rejected_when_no_cookie(anon: TestClient) -> None:
    assert anon.get("/").status_code == 401


def test_post_rejected_when_csrf_header_missing(client: TestClient) -> None:
    del client.headers["x-csrf-token"]
    assert client.post("/anything").status_code == 403


def test_post_passes_csrf_when_header_matches(client: TestClient) -> None:
    assert client.post("/anything").status_code == 404


def test_security_headers_set_when_page_served(client: TestClient) -> None:
    headers = client.get("/").headers
    assert headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in headers["content-security-policy"]


def test_api_serves_the_start_page_when_no_files_are_indexed(client: TestClient) -> None:
    page = client.get("/")

    assert page.status_code == 200
    assert "No files are indexed yet." in page.text
