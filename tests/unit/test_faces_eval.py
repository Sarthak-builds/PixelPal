from eval.faces_eval import format_report, run_faces_eval


def test_clean_identities_never_merge_when_noise_is_default() -> None:
    result = run_faces_eval(seed=1, photos=60, identities=5)

    assert result.faces > 0 and result.assigned > 0
    assert result.bcubed.precision == 1.0  # recall is measured, not asserted: see the report
    assert result.merge_rate == 0.0


def test_eval_is_deterministic_when_seed_fixed() -> None:
    assert run_faces_eval(seed=2, photos=40, identities=4) == run_faces_eval(
        seed=2, photos=40, identities=4
    )


def test_report_lists_measured_rows_and_real_faces_as_not_measured() -> None:
    default = run_faces_eval(seed=1, photos=40, identities=4)
    siblings = run_faces_eval(seed=1, photos=40, identities=4, siblings=0.8)

    text = format_report([("default", default), ("siblings", siblings)], "abc1234")

    assert "BCubed" in text and "abc1234" in text
    assert "not measured" in text
