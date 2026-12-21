import json
from pathlib import Path

from worker.eval import ROOT, load_prediction, load_samples, main, render_report, score

SAMPLES = ROOT / "samples"


def _perfect_prediction(sample_json: Path) -> dict:
    expected = json.loads(sample_json.read_text(encoding="utf-8"))
    return {"invoice": expected["invoice"], "needs_review": []}


def _write_predictions(folder: Path, stems_to_predict: list[str] | None = None, mutate=None) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for pdf in sorted(SAMPLES.glob("*.pdf")):
        if stems_to_predict is not None and pdf.stem not in stems_to_predict:
            continue
        prediction = _perfect_prediction(pdf.with_suffix(".json"))
        if mutate and pdf.stem == mutate[0]:
            prediction = mutate[1](prediction)
        (folder / f"{pdf.stem}.json").write_text(json.dumps(prediction), encoding="utf-8")


def test_perfect_predictions_score_100_percent(tmp_path):
    _write_predictions(tmp_path)
    results = [score(s, load_prediction(tmp_path, s.stem)) for s in load_samples(SAMPLES)]
    assert all(all(r.field_ok.values()) for r in results)
    assert all(r.clean_pass for r in results)
    report = render_report(results, tmp_path)
    assert "Invoices fully correct: 100.0%" in report


def test_one_wrong_total_lowers_only_that_invoice(tmp_path):
    def wrong_total(p):
        p["invoice"]["total"] = str(float(p["invoice"]["total"]) + 1)  # total now wrong by 1.00
        return p

    _write_predictions(tmp_path, mutate=("de-de-01", wrong_total))
    results = {s.stem: score(s, load_prediction(tmp_path, s.stem)) for s in load_samples(SAMPLES)}
    assert results["de-de-01"].field_ok["total"] is False
    assert results["de-de-01"].clean_pass is False  # math fails
    assert results["en-us-01"].field_ok["total"] is True


def test_numeric_formatting_differences_are_not_errors(tmp_path):
    def same_value_other_format(p):
        p["invoice"]["total"] = p["invoice"]["total"] + "0"  # 1207.570 is still 1207.57
        return p

    _write_predictions(tmp_path, mutate=("de-de-01", same_value_other_format))
    result = score(next(s for s in load_samples(SAMPLES) if s.stem == "de-de-01"),
                   load_prediction(tmp_path, "de-de-01"))
    assert result.field_ok["total"] is True


def test_missing_predictions_count_as_incorrect(tmp_path):
    _write_predictions(tmp_path, stems_to_predict=["en-us-01"])
    samples = load_samples(SAMPLES)
    results = [score(s, load_prediction(tmp_path, s.stem)) for s in samples]
    report = render_report(results, tmp_path)
    assert "Coverage: 1 of 27 samples have predictions" in report
    missing = next(r for r in results if r.sample.stem == "de-de-01")
    assert not any(missing.field_ok.values())


def test_no_predictions_reports_zero_with_an_explanation(tmp_path):
    results = [score(s, None) for s in load_samples(SAMPLES)]
    report = render_report(results, tmp_path)
    assert "Coverage: 0 of 27" in report
    assert "nothing has been run yet" in report


def test_report_has_per_language_table(tmp_path):
    results = [score(s, None) for s in load_samples(SAMPLES)]
    report = render_report(results, tmp_path)
    for language in ("de", "en", "fr", "es", "it", "pt", "nl"):
        assert f"| {language} |" in report


def test_live_flag_refuses_to_run_without_the_pipeline(tmp_path, capsys):
    code = main(["--live", "--out", str(tmp_path / "x.md")])
    assert code == 2
    assert not (tmp_path / "x.md").exists()
    assert "not built yet" in capsys.readouterr().err


def test_main_writes_the_report(tmp_path):
    out = tmp_path / "baseline.md"
    code = main(["--predictions", str(tmp_path / "none"), "--out", str(out)])
    assert code == 0
    assert out.read_text(encoding="utf-8").startswith("# Baseline evaluation")
