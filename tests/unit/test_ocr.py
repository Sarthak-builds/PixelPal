from pixelpal.perception.ocr import FakeOcrEngine, read_text

PHOTO = b"photo-bytes"


def test_ocr_skipped_when_photo_has_no_text_boxes() -> None:
    engine = FakeOcrEngine({PHOTO: []})

    assert read_text(engine, PHOTO, min_boxes=3) == []
    assert engine.detect_calls == 1  # the gate costs one detector pass
    assert engine.recognise_calls == 0  # and recognition never ran


def test_ocr_skipped_when_boxes_are_fewer_than_the_gate() -> None:
    engine = FakeOcrEngine({PHOTO: ["one", "two"]})

    assert read_text(engine, PHOTO, min_boxes=3) == []
    assert engine.recognise_calls == 0


def test_text_read_when_boxes_reach_the_gate() -> None:
    engine = FakeOcrEngine({PHOTO: ["one", "two", "three"]})

    assert read_text(engine, PHOTO, min_boxes=3) == ["one", "two", "three"]
    assert (engine.detect_calls, engine.recognise_calls) == (1, 1)
