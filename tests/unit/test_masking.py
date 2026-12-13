"""Masking tests. Numbers are built inside the tests, never written as valid literals."""

import re

from hypothesis import given
from hypothesis import strategies as st

from pixelpal.perception.id_docs import verhoeff_valid
from pixelpal.perception.masking import mask_ids

KEY = b"test-key-not-a-secret"


def make_valid_aadhaar(prefix11: str) -> str:
    """Append the one check digit that makes the Verhoeff checksum pass."""
    return next(prefix11 + d for d in "0123456789" if verhoeff_valid(prefix11 + d))


def make_invalid_aadhaar(prefix11: str) -> str:
    return next(prefix11 + d for d in "0123456789" if not verhoeff_valid(prefix11 + d))


def test_aadhaar_masked_when_checksum_valid() -> None:
    number = make_valid_aadhaar("23456789012")
    spaced = f"{number[:4]} {number[4:8]} {number[8:]}"

    result = mask_ids(f"UID {spaced} end", hmac_key=KEY)

    assert result.text == f"UID XXXX XXXX {number[-4:]} end"
    assert number not in result.text
    assert spaced not in result.text
    assert [d.kind for d in result.detections] == ["aadhaar"]


def test_pan_masked_when_pattern_matches() -> None:
    pan = "ABCDE" + "1234" + "F"  # fake SPECIMEN pattern

    result = mask_ids(f"PAN {pan}.", hmac_key=KEY)

    assert result.text == "PAN XXXXXX234F."
    assert pan not in result.text
    assert [d.kind for d in result.detections] == ["pan"]


def test_ocr_digit_confusions_normalised() -> None:
    number = make_valid_aadhaar("23456789012")
    # Real OCR errors: 0 read as O, 1 read as I or l, 5 as S, 8 as B.
    noisy = number.replace("0", "O").replace("1", "I", 1).replace("5", "S").replace("8", "B")
    assert noisy != number
    plain = mask_ids(number, hmac_key=KEY)

    result = mask_ids(f"x {noisy} y", hmac_key=KEY)

    assert result.text == f"x XXXX XXXX {number[-4:]} y"
    assert result.detections[0].hmac_hex == plain.detections[0].hmac_hex  # same number, same tag


def test_ocr_confusions_not_applied_when_text_is_a_word() -> None:
    assert mask_ids("BOSSBOSSBOSS", hmac_key=KEY).detections == []


def test_number_left_alone_when_checksum_invalid() -> None:
    number = make_invalid_aadhaar("23456789012")
    text = f"id {number[:4]}-{number[4:8]}-{number[8:]}"

    result = mask_ids(text, hmac_key=KEY)

    assert result.text == text
    assert result.detections == []


def test_output_never_holds_raw_digits_when_masked() -> None:
    number = make_valid_aadhaar("34567890123")
    result = mask_ids(f"{number[:4]} {number[4:8]} {number[8:]}", hmac_key=KEY)

    dumped = repr(result) + result.model_dump_json()
    assert number not in dumped
    assert number[:8] not in dumped


def test_hmac_differs_when_key_differs() -> None:
    text = make_valid_aadhaar("23456789012")
    a = mask_ids(text, hmac_key=b"key-one")
    b = mask_ids(text, hmac_key=b"key-two")
    assert a.detections[0].hmac_hex != b.detections[0].hmac_hex


def test_empty_key_rejected_without_leaking_text() -> None:
    number = make_valid_aadhaar("23456789012")
    try:
        mask_ids(number, hmac_key=b"")
    except ValueError as exc:
        assert number not in str(exc)
    else:
        raise AssertionError("empty key must raise")


def test_verhoeff_known_vector_valid_when_check_digit_correct() -> None:
    assert verhoeff_valid("2363")  # Wikipedia example: payload 236, check digit 3
    assert not verhoeff_valid("2364")


@given(
    prefix=st.text(alphabet="0123456789", min_size=11, max_size=11),
    sep=st.sampled_from(["", " ", "-"]),
    pad=st.text(alphabet="abc .,:\n", max_size=6),
)
def test_no_valid_number_survives_when_masked(prefix: str, sep: str, pad: str) -> None:
    number = make_valid_aadhaar(prefix)
    spaced = sep.join([number[:4], number[4:8], number[8:]])

    out = mask_ids(f"{pad}{spaced}{pad}", hmac_key=KEY).text

    assert number not in out.replace(" ", "").replace("-", "")
    assert not _valid_12_digit_runs_left(out)


@given(text=st.text(alphabet="0123456789OIlSB -ab\n", max_size=60))
def test_no_valid_number_survives_when_text_is_random(text: str) -> None:
    out = mask_ids(text, hmac_key=KEY).text
    assert not _valid_12_digit_runs_left(out)


def _valid_12_digit_runs_left(text: str) -> bool:
    compact = re.sub(r"(?<=\d)[ -](?=\d)", "", text)
    return any(verhoeff_valid(m) for m in re.findall(r"(?<!\d)\d{12}(?!\d)", compact))


def test_valid_window_masked_when_inside_longer_digit_run() -> None:
    number = make_valid_aadhaar("23456789012")
    # 13 digits: a valid 12-digit window with a digit on each side of it.
    for text in (f"7{number}", f"{number}7", f"77{number}77"):
        out = mask_ids(f"ref {text} end", hmac_key=KEY).text

        assert number not in out
        assert not _valid_windows_left(out)


def _valid_windows_left(text: str) -> bool:
    return any(
        verhoeff_valid(run[i : i + 12])
        for run in re.findall(r"\d{12,}", text)
        for i in range(len(run) - 11)
    )
