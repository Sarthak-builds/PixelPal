# ruff: noqa: F811 - the conn fixture of the pipeline tests is imported and used by name
from tests.unit.test_query_pipeline import NOW, conn, count, deps  # noqa: F401

from pixelpal.query.pipeline import ask

SECRET_POINT = ("12.9716", "77.5946")
SECRET_PATH = ("C:/private", "holiday.jpg")
QUERIES = [
    "who was with Ravi yesterday",
    "how many times was I at Cafe",
    "when did I last see Ravi",
    "where was I last weekend",
    "what did I do in March",
    "show my aadhaar card",
    "photos of Ravi",
    "tell me about Ravi",
    "tell me about Cafe",
    "blorp zing wibble",
]


def test_no_coordinate_or_file_path_in_answers_or_query_tables(conn) -> None:  # type: ignore[no-untyped-def]
    conn.execute("update photos set gps_lat = 12.9716, gps_lon = 77.5946")
    conn.execute(
        "insert into files values ('C:/private/holiday.jpg', 'photo1', 1, 1, 'present', 'x', 'x')"
    )
    seen: list[str] = []

    for query in QUERIES:
        outcome = ask(conn, deps(), query, now=NOW, new=True)
        seen += [outcome.answer.text, *(c.label for c in outcome.answer.chips)]
    for table in ("answers", "sessions", "query_log"):
        seen.append(str(conn.execute(f"select * from {table}").fetchall()))  # noqa: S608

    everything = "\n".join(seen)
    for secret in (*SECRET_POINT, *SECRET_PATH):
        assert secret not in everything, secret
    assert count(conn, "answers") == len(QUERIES)
