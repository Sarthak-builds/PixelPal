from datetime import UTC, datetime
from typing import Any

from pixelpal.query.render import render
from pixelpal.query.types import PlanResult, Slot, Slots, TimeRange


def plan(rows: list[dict[str, Any]], photos: tuple[str, ...] = ("h1",)) -> PlanResult:
    return PlanResult(rows=rows, photo_ids=photos)


def test_who_with_lists_names_when_rows_exist() -> None:
    rows = [
        {"person_id": 1, "name": "Ravi", "episodes": 3},
        {"person_id": 2, "name": None, "episodes": 1},
    ]

    answer = render("who_with", plan(rows), Slots())

    assert "Ravi" in answer.text
    assert "person 2" in answer.text
    assert answer.photo_ids == ("h1",)


def test_last_seen_person_shows_dates_and_place() -> None:
    rows = [
        {
            "episode_id": 4,
            "start_utc": "2026-05-01T10:00:00Z",
            "end_utc": "2026-05-01T12:00:00Z",
            "place_name": "Goa",
        }
    ]

    assert "Goa" in render("last_seen_person", plan(rows), Slots()).text


def test_count_events_shows_count() -> None:
    assert "7" in render("count_events", plan([{"count": 7}]), Slots()).text


def test_where_was_i_shows_place_and_unknown_place() -> None:
    rows = [
        {"place_id": 1, "place_name": "Pune", "locality": "MH", "episodes": 2},
        {"place_id": 2, "place_name": None, "locality": None, "episodes": 1},
    ]

    text = render("where_was_i", plan(rows), Slots()).text

    assert "Pune" in text
    assert "an unknown place" in text


def test_timeline_lists_episodes() -> None:
    rows = [
        {
            "episode_id": 9,
            "start_utc": "2026-05-01T10:00:00Z",
            "end_utc": "2026-05-01T12:00:00Z",
            "photo_count": 12,
            "place_name": None,
        }
    ]

    text = render("timeline", plan(rows), Slots()).text

    assert "12" in text
    assert "an unknown place" in text


def test_find_document_shows_type_and_masked_number() -> None:
    rows = [
        {"document_id": 3, "doc_type": "passport", "masked_number": "XXXX1234", "photo_count": 2}
    ]

    text = render("find_document", plan(rows), Slots()).text

    assert "passport" in text
    assert "XXXX1234" in text


def test_about_entity_shows_label_and_detail() -> None:
    rows = [{"kind": "person", "id": "1", "label": "Ravi", "depth": 0, "detail": "friend"}]

    text = render("about_entity", plan(rows), Slots()).text

    assert "Ravi" in text
    assert "friend" in text


def test_find_photos_counts_photos() -> None:
    rows = [{"content_hash": "h1", "score": 0.9}, {"content_hash": "h2", "score": 0.8}]

    answer = render("find_photos", plan(rows, ("h1", "h2")), Slots())

    assert "2" in answer.text
    assert answer.photo_ids == ("h1", "h2")


def test_no_results_says_so_and_offers_chips() -> None:
    slots = Slots(people=(Slot("person", 1, "ravi", 95.0),))

    answer = render("who_with", plan([], ()), slots)

    assert answer.text.startswith("I found nothing for that.")
    assert [(c.kind, c.label, c.slot_id) for c in answer.chips] == [("person", "ravi", 1)]


def test_out_of_scope_text() -> None:
    assert render("out_of_scope", plan([]), Slots()).text == "I can't answer that yet."


def test_ambiguous_slots_add_question_and_chips_and_keep_results() -> None:
    slots = Slots(ambiguous=(Slot("person", 1, "Ravi K", 90.0), Slot("person", 2, "Ravi S", 88.0)))

    answer = render("count_events", plan([{"count": 2}]), slots)

    assert "Did you mean Ravi K or Ravi S?" in answer.text
    assert "2" in answer.text
    assert [c.slot_id for c in answer.chips] == [1, 2]


def test_time_chip_shows_dates() -> None:
    rng = TimeRange(datetime(2026, 5, 1, tzinfo=UTC), datetime(2026, 6, 1, tzinfo=UTC))

    answer = render("count_events", plan([{"count": 1}]), Slots(time=rng))

    assert [(c.kind, c.label) for c in answer.chips] == [("time", "2026-05-01 to 2026-06-01")]


def test_find_document_text_has_no_path_or_coordinate() -> None:
    rows = [
        {
            "document_id": 3,
            "doc_type": "passport",
            "masked_number": "XXXX1234",
            "photo_count": 2,
            "path": "C:/x.jpg",
            "lat": 1.5,
        }
    ]

    text = render("find_document", plan(rows), Slots()).text

    assert "C:/x.jpg" not in text
    assert "1.5" not in text


def test_provenance_id_passes_through() -> None:
    assert render("count_events", plan([{"count": 1}]), Slots(), provenance_id=5).provenance_id == 5
