from pixelpal.config import Settings
from pixelpal.perception.id_docs import DocParams, IdDetection, classify_document

PARAMS = DocParams.from_settings(Settings())
AADHAAR = IdDetection(kind="aadhaar", masked_number="XXXX XXXX 1234", number_hmac="h-aadhaar")


def test_aadhaar_type_chosen_when_keywords_and_number_present() -> None:
    text = "Government of India आधार XXXX XXXX 1234"

    result = classify_document(text, [AADHAAR], None, params=PARAMS)

    assert result.doc_type == "aadhaar"
    assert result.masked_number == "XXXX XXXX 1234"
    assert result.number_hmac == "h-aadhaar"
    assert result.confidence >= PARAMS.conf_min


def test_pan_type_chosen_when_pan_number_and_keyword_present() -> None:
    pan = IdDetection(kind="pan", masked_number="XXXXXX234F", number_hmac="h-pan")

    result = classify_document("INCOME TAX DEPARTMENT XXXXXX234F", [pan], None, params=PARAMS)

    assert (result.doc_type, result.number_hmac) == ("pan", "h-pan")


def test_passport_type_chosen_when_weak_number_and_keyword_present() -> None:
    number = IdDetection(kind="passport", masked_number="XXXX4567", number_hmac="h-pp")

    result = classify_document("Passport Republic of India XXXX567", [number], None, params=PARAMS)

    assert (result.doc_type, result.number_hmac) == ("passport", "h-pp")


def test_licence_not_typed_when_weak_number_has_no_keyword() -> None:
    number = IdDetection(kind="driving_licence", masked_number="XXXXXXXXXXX2345", number_hmac="h")

    result = classify_document("receipt total 100", [number], None, params=PARAMS)

    assert result.doc_type == "none"  # a bare pattern is too weak: 0.3 is under `other_min`


def test_other_when_only_generic_keywords_and_image_match() -> None:
    result = classify_document("Government of India identity card", [], 0.5, params=PARAMS)

    assert result.doc_type == "other"
    assert result.number_hmac is None


def test_none_when_no_document_signal() -> None:
    result = classify_document("beach goa sunset", [], 0.9, params=PARAMS)

    assert result.doc_type == "none"  # the image alone never makes a document


def test_image_signal_lifts_two_keywords_over_the_type_threshold() -> None:
    text = "Aadhaar UIDAI"

    without = classify_document(text, [], 0.0, params=PARAMS)
    with_image = classify_document(text, [], 0.5, params=PARAMS)

    assert (without.doc_type, with_image.doc_type) == ("other", "aadhaar")
    assert with_image.number_hmac is None  # no number: a detection only
    assert "image" in with_image.signals


def test_signals_hold_rule_names_only() -> None:
    result = classify_document(
        "Government of India आधार XXXX XXXX 1234", [AADHAAR], 0.4, params=PARAMS
    )

    assert result.signals == ("number:aadhaar", "keywords:1", "image")


def test_aadhaar_not_typed_when_only_a_checksum_number_and_image_match() -> None:
    """Real-gallery finding: a valid 12-digit number is not enough (phone and payment numbers)."""
    text = "pay to 919876543210 ref XXXX XXXX 1234"

    result = classify_document(text, [AADHAAR], 0.9, params=PARAMS)

    assert result.doc_type != "aadhaar"


def test_aadhaar_typed_when_checksum_number_has_an_aadhaar_keyword() -> None:
    result = classify_document("aadhaar XXXX XXXX 1234", [AADHAAR], None, params=PARAMS)

    assert result.doc_type == "aadhaar"
