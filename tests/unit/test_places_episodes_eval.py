from eval.places_episodes_eval import format_report, run


def test_eval_reports_target_scores_and_marks_real_runs_not_measured_when_run_on_gallery() -> None:
    results = run((1,))

    assert results[0].segmenter.f1 >= 0.85
    assert results[0].database.f1 >= 0.85
    assert results[0].place_top1 >= 0.9
    report = format_report(results, "abc1234")
    assert "not measured" in report
    assert "| 1 | database |" in report
