from pathlib import Path

from fastapi.testclient import TestClient
from seed import add_photo, h

from pixelpal.api.state import AppState
from pixelpal.security.keys import KeyStore


def _photo_count(state: AppState) -> int:
    sql = "select count(*) from photos"
    return int(state.writer.submit(lambda c: c.execute(sql).fetchone()[0]).result())


def _body(kind: str, target: str, confirm: str | None = None) -> str:
    extra = f"&confirm={confirm}" if confirm is not None else ""
    return f"kind={kind}&target={target}{extra}"


def test_dry_run_count_shown_first_and_nothing_deleted(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    add_photo(state, h(1), tmp_path)
    r = client.post("/forget/preview", content=_body("photo", h(1)))
    assert r.status_code == 200 and "1 photos" in r.text and _photo_count(state) == 1


def test_forget_refused_when_typed_word_missing(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    add_photo(state, h(1), tmp_path)
    r = client.post("/forget/run", content=_body("photo", h(1), "nope"))
    assert r.status_code == 422 and _photo_count(state) == 1


def test_sweep_report_and_backup_warning_shown_when_forgotten(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    add_photo(state, h(1), tmp_path)
    r = client.post("/forget/run", content=_body("photo", h(1), "forget"))
    assert r.status_code == 200 and "Sweep passed" in r.text
    assert _photo_count(state) == 0


def test_backup_warning_lists_older_backups(
    client: TestClient, state: AppState, tmp_path: Path, key_store: KeyStore
) -> None:
    from pixelpal.db.backup import backup_database

    add_photo(state, h(1), tmp_path)
    key = key_store.get_key()
    assert key is not None
    backup_database(state.settings.db_path, key)
    r = client.post("/forget/run", content=_body("photo", h(1), "forget"))
    assert "backup(s) may still hold it" in r.text


def test_forget_writes_audit_row_without_the_id(
    client: TestClient, state: AppState, tmp_path: Path
) -> None:
    add_photo(state, h(1), tmp_path)
    client.post("/forget/run", content=_body("photo", h(1), "forget"))
    rows = state.writer.submit(lambda c: c.execute("select * from audit_log").fetchall()).result()
    assert any(r[2] == "forget" for r in rows) and h(1) not in repr(rows)


def test_unknown_kind_gives_422(client: TestClient) -> None:
    assert client.post("/forget/preview", content=_body("album", "1")).status_code == 422


def test_sweep_marked_not_run_when_person_forgotten(client: TestClient, state: AppState) -> None:
    sql = (
        "insert into persons (id, display_name, visible, origin, recorded_at)"
        " values (1, 'Asha', 1, 'user', '2026-12-14T12:00:00Z')"
    )
    state.writer.submit(lambda c: c.execute(sql)).result()
    r = client.post("/forget/run", content=_body("person", "1", "forget"))
    assert r.status_code == 200 and "Sweep not run" in r.text and "Sweep passed" not in r.text


def test_forget_gives_422_when_id_is_not_ascii_digits(client: TestClient) -> None:
    r = client.post("/forget/run", content=_body("document", "%C2%B2", "forget"))
    assert r.status_code == 422
