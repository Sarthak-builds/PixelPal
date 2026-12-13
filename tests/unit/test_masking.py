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


def test_spaced_run_number_masked_when_split_by_spaces() -> None:
    number = make_valid_aadhaar("23456789012")
    # A longer spaced run; the valid number starts one digit later and is grouped 3-4-4.
    run = f"7 {number[:3]} {number[3:7]} {number[7:]}"

    result = mask_ids(f"id {run} end", hmac_key=KEY)

    assert [d.kind for d in result.detections] == ["aadhaar"]
    assert f"XXXX XXXX {number[-4:]}" in result.text
    assert result.text.startswith("id 7 ")  # the digit before the number stays


def test_trailing_digit_kept_when_aadhaar_is_followed_by_spaced_digit() -> None:
    number = make_valid_aadhaar("23456789012")
    spaced = f"{number[:4]} {number[4:8]} {number[8:]}"

    result = mask_ids(f"ref {spaced} 3 end", hmac_key=KEY)

    assert result.text == f"ref XXXX XXXX {number[-4:]} 3 end"


@given(
    cuts=st.lists(st.integers(min_value=1, max_value=11), max_size=4, unique=True),
    sep=st.sampled_from([" ", "-"]),
    before=st.text(alphabet="0123456789", max_size=3),
)
def test_number_masked_for_any_grouping_inside_a_spaced_run(
    cuts: list[int], sep: str, before: str
) -> None:
    number = make_valid_aadhaar("23456789012")
    points = [0, *sorted(cuts), 12]
    groups = [number[a:b] for a, b in zip(points, points[1:], strict=False)]
    text = f"id {sep.join([before, *groups]) if before else sep.join(groups)} end"

    result = mask_ids(text, hmac_key=KEY)

    compact = re.sub(r"(?<=\d)[ -](?=\d)", "", result.text)
    leftover = [
        run[k : k + 12]
        for run in re.findall(r"\d{12,}", compact)
        for k in range(len(run) - 11)
        if verhoeff_valid(run[k : k + 12])
    ]
    assert result.detections
    assert leftover == []


def test_passport_number_masked_when_pattern_matches() -> None:
    result = mask_ids("Passport No M1234567 Place", hmac_key=b"k")

    assert [d.kind for d in result.detections] == ["passport"]
    assert "M1234567" not in result.text
    assert "XXXX4567" in result.text


def test_driving_licence_number_masked_when_pattern_matches_with_separators() -> None:
    result = mask_ids("DL No KA01 20110012345 valid", hmac_key=b"k")

    assert [d.kind for d in result.detections] == ["driving_licence"]
    assert "20110012345" not in result.text
    assert result.text.endswith("2345 valid")
