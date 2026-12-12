"""Eval loop dashboard: parse, honesty, regressions, XSS, determinism (#37 / #108)."""

from __future__ import annotations

from pathlib import Path

import pytest

from jazz_scribe.selftest.evals_dashboard import (
    build_dashboard_model,
    compute_regressions,
    generate_dashboard,
    load_history_records_dashboard,
    metric_quality_for_run,
    normalize_run_view,
    render_index_html,
    render_summary_md,
    resolve_under,
    safe_rel_link,
)
from jazz_scribe.selftest.evals_loop import (
    CorpusRunResult,
    EvalsLoopResult,
    EvalsState,
    _history_summary,
)

FIX = Path(__file__).resolve().parent / "fixtures" / "evals_dashboard"


def _copy_fixture_history(dst: Path) -> Path:
    hist = dst / "history"
    hist.mkdir(parents=True)
    src = FIX / "runs.jsonl"
    (hist / "runs.jsonl").write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return hist / "runs.jsonl"


def test_load_empty_and_missing(tmp_path: Path) -> None:
    missing, skipped = load_history_records_dashboard(tmp_path / "nope.jsonl")
    assert missing == [] and skipped == 0
    empty = tmp_path / "empty.jsonl"
    empty.write_text("", encoding="utf-8")
    rows, skipped2 = load_history_records_dashboard(empty)
    assert rows == [] and skipped2 == 0


def test_load_skips_broken_and_keeps_legacy_schema1(tmp_path: Path) -> None:
    path = _copy_fixture_history(tmp_path)
    rows, skipped = load_history_records_dashboard(path, limit=50)
    assert skipped >= 2  # not-json + no_run_id
    ids = [r["run_id"] for r in rows]
    assert "evals-legacy-1" in ids
    assert "evals-measured-b" in ids
    legacy = next(r for r in rows if r["run_id"] == "evals-legacy-1")
    assert legacy.get("history_schema_version") is None


def test_metric_quality_honesty() -> None:
    assert metric_quality_for_run({"perfect_hyp": True}) == "synthetic"
    assert metric_quality_for_run({"perfect_hyp": False, "mode": "offline-loop"}) == "measured"
    assert metric_quality_for_run({"mode": "smoke", "perfect_hyp": False}) == "synthetic"
    assert metric_quality_for_run({"run_id": "x"}) == "unknown"
    assert metric_quality_for_run({"metric_quality": "measured", "perfect_hyp": True}) == "measured"


def test_history_summary_writes_schema2() -> None:
    result = EvalsLoopResult(
        run_id="evals-t",
        started_at="2026-12-11T00:00:00Z",
        ended_at="2026-12-11T00:00:01Z",
        mode="smoke",
        target_tier=0,
        asr_profile="balanced",
        perfect_hyp=True,
        live_skipped=True,
        live_note=None,
        corpora=[
            CorpusRunResult(
                corpus_id="smoke_ru",
                tier=0,
                golden=True,
                tags=[],
                pass_=True,
                wer=0.0,
                cer=0.0,
                metrics={"rtf": 0.01},
            )
        ],
        pass_=True,
        app_version="0.1.33",
    )
    rec = _history_summary(result)
    assert rec["history_schema_version"] == 2
    assert rec["metric_quality"] == "synthetic"
    assert rec["mean_wer"] == 0.0
    assert rec["mean_rtf"] == pytest.approx(0.01)


def _corp(*ids: str) -> list[dict[str, str]]:
    return [{"id": i} for i in ids]


def test_regressions_wer_and_rtf_measured_only() -> None:
    runs = [
        {
            "run_id": "a",
            "mode": "offline-loop",
            "perfect_hyp": False,
            "asr_profile": "balanced",
            "corpora": _corp("smoke_ru"),
            "metric_quality": "measured",
            "mean_wer": 0.10,
            "mean_rtf": 0.40,
            "golden_fail": False,
        },
        {
            "run_id": "b",
            "mode": "offline-loop",
            "perfect_hyp": False,
            "asr_profile": "balanced",
            "corpora": _corp("smoke_ru"),
            "metric_quality": "measured",
            "mean_wer": 0.18,
            "mean_rtf": 0.55,
            "golden_fail": False,
        },
        {
            "run_id": "syn",
            "mode": "smoke",
            "perfect_hyp": True,
            "asr_profile": "balanced",
            "corpora": _corp("smoke_ru"),
            "metric_quality": "synthetic",
            "mean_wer": 0.0,
            "mean_rtf": 0.0,
            "golden_fail": False,
        },
    ]
    regs = compute_regressions(runs, wer_tol=0.05, rtf_rel=0.25)
    by_id = {r["run_id"]: r for r in regs}
    assert "b" in by_id
    msgs = " ".join(by_id["b"]["messages"])
    assert "mean_wer" in msgs
    assert "mean_rtf" in msgs
    assert "syn" not in by_id  # no prior same mode/quality comparable regression forced


def test_incomparable_modes_do_not_cross_regress() -> None:
    runs = [
        {
            "run_id": "smoke1",
            "mode": "smoke",
            "perfect_hyp": True,
            "asr_profile": "balanced",
            "corpora": _corp("smoke_ru"),
            "metric_quality": "synthetic",
            "mean_wer": 0.0,
            "mean_rtf": None,
            "golden_fail": False,
        },
        {
            "run_id": "offline1",
            "mode": "offline-loop",
            "perfect_hyp": False,
            "asr_profile": "balanced",
            "corpora": _corp("smoke_ru"),
            "metric_quality": "measured",
            "mean_wer": 0.5,
            "mean_rtf": 1.0,
            "golden_fail": False,
        },
    ]
    assert compute_regressions(runs, wer_tol=0.05) == []


def test_regressions_skip_different_asr_profile_case_a() -> None:
    """Case A (#236): different asr_profile must not false-alert WER/RTF."""
    runs = [
        {
            "run_id": "fast-run",
            "mode": "offline-loop",
            "perfect_hyp": False,
            "asr_profile": "fast",
            "corpora": _corp("smoke_ru"),
            "metric_quality": "measured",
            "mean_wer": 0.20,
            "mean_rtf": 0.30,
            "golden_fail": False,
        },
        {
            "run_id": "accurate-run",
            "mode": "offline-loop",
            "perfect_hyp": False,
            "asr_profile": "accurate",
            "corpora": _corp("smoke_ru"),
            "metric_quality": "measured",
            "mean_wer": 0.35,
            "mean_rtf": 0.80,
            "golden_fail": False,
        },
    ]
    assert compute_regressions(runs, wer_tol=0.05, rtf_rel=0.25) == []


def test_regressions_skip_different_corpora_case_b() -> None:
    """Case B (#236): different corpus id sets must not false-alert WER."""
    runs = [
        {
            "run_id": "one-corpus",
            "mode": "offline-loop",
            "perfect_hyp": False,
            "asr_profile": "balanced",
            "corpora": _corp("smoke_ru"),
            "metric_quality": "measured",
            "mean_wer": 0.10,
            "mean_rtf": 0.40,
            "golden_fail": False,
        },
        {
            "run_id": "three-corpora",
            "mode": "offline-loop",
            "perfect_hyp": False,
            "asr_profile": "balanced",
            "corpora": _corp("smoke_ru", "meeting_ru", "hard_ru"),
            "metric_quality": "measured",
            "mean_wer": 0.25,
            "mean_rtf": 0.40,
            "golden_fail": False,
        },
    ]
    assert compute_regressions(runs, wer_tol=0.05, rtf_rel=0.25) == []


def test_regressions_true_when_comparable_case_c() -> None:
    """Case C (#236): same profile+corpora still alerts real WER/RTF regression."""
    runs = [
        {
            "run_id": "baseline",
            "mode": "offline-loop",
            "perfect_hyp": False,
            "asr_profile": "balanced",
            "corpora": _corp("smoke_ru", "meeting_ru"),
            "metric_quality": "measured",
            "mean_wer": 0.10,
            "mean_rtf": 0.40,
            "golden_fail": False,
        },
        {
            "run_id": "worse",
            "mode": "offline-loop",
            "perfect_hyp": False,
            "asr_profile": "balanced",
            "corpora": _corp("meeting_ru", "smoke_ru"),  # same set, different order
            "metric_quality": "measured",
            "mean_wer": 0.18,
            "mean_rtf": 0.55,
            "golden_fail": False,
        },
    ]
    regs = compute_regressions(runs, wer_tol=0.05, rtf_rel=0.25)
    assert len(regs) == 1
    assert regs[0]["run_id"] == "worse"
    assert regs[0]["vs"] == "baseline"
    msgs = " ".join(regs[0]["messages"])
    assert "mean_wer" in msgs
    assert "mean_rtf" in msgs


def test_regressions_skip_missing_profile_or_corpora() -> None:
    """Legacy rows without asr_profile/corpora must not false-alert (#236)."""
    runs = [
        {
            "run_id": "legacy",
            "mode": "offline-loop",
            "perfect_hyp": False,
            "metric_quality": "measured",
            "mean_wer": 0.10,
            "mean_rtf": 0.40,
            "golden_fail": False,
        },
        {
            "run_id": "newer",
            "mode": "offline-loop",
            "perfect_hyp": False,
            "asr_profile": "balanced",
            "corpora": _corp("smoke_ru"),
            "metric_quality": "measured",
            "mean_wer": 0.30,
            "mean_rtf": 0.80,
            "golden_fail": False,
        },
    ]
    assert compute_regressions(runs, wer_tol=0.05, rtf_rel=0.25) == []


def test_xss_escaped_in_html(tmp_path: Path) -> None:
    _copy_fixture_history(tmp_path)
    EvalsState(target_tier=0).save(tmp_path / "state.json")
    model = build_dashboard_model(evals_dir=tmp_path)
    html_doc = render_index_html(model)
    assert "<script>xss</script>" not in html_doc
    escaped = ("\\u003cscript\\u003exss\\u003c/script\\u003e" in html_doc
               or "&lt;script&gt;" in html_doc)
    assert escaped
    # JSON embed must not contain raw closing script from run_id
    assert "</script>xss" not in html_doc


def test_path_escape_rejected(tmp_path: Path) -> None:
    base = tmp_path / "allow"
    base.mkdir()
    with pytest.raises(ValueError, match="escapes"):
        resolve_under(base, Path("..") / "outside")
    assert safe_rel_link("../evil/x.md") is None
    assert safe_rel_link("../reports/evals-1.md") == "../reports/evals-1.md"
    assert safe_rel_link("reports/evals-1.md") == "reports/evals-1.md"
    assert safe_rel_link("../reports/<script>.md") is None


def test_generate_dashboard_deterministic(tmp_path: Path) -> None:
    _copy_fixture_history(tmp_path)
    EvalsState(target_tier=1, streak_pass=2, last_run_id="evals-measured-b").save(
        tmp_path / "state.json"
    )
    out = tmp_path / "dashboard"
    m1, h1, md1 = generate_dashboard(evals_dir=tmp_path, out_dir=out, write_data_json=True)
    html1 = h1.read_text(encoding="utf-8")
    sum1 = md1.read_text(encoding="utf-8")
    # Freeze generated_at for byte compare of body after second build
    m2, h2, md2 = generate_dashboard(evals_dir=tmp_path, out_dir=out)
    # Same run set / regressions regardless of clock
    assert [r["run_id"] for r in m1["runs"]] == [r["run_id"] for r in m2["runs"]]
    assert m1["regressions"] == m2["regressions"]
    assert m1["honesty"]["synthetic_run_count"] >= 1
    assert m1["honesty"]["measured_run_count"] >= 1
    assert "synthetic" in sum1
    assert "Regressions" in sum1 or "regressions" in sum1.lower()
    assert h2.is_file() and md2.is_file()
    assert "dashboard-data" in html1
    # measured-only filter
    m3, _, _ = generate_dashboard(
        evals_dir=tmp_path, out_dir=tmp_path / "dash2", measured_only=True
    )
    assert all(r["metric_quality"] == "measured" for r in m3["runs"])


def test_cli_evals_dashboard(tmp_path: Path) -> None:
    _copy_fixture_history(tmp_path)
    EvalsState().save(tmp_path / "state.json")
    from jazz_scribe.cli import main

    code = main(
        [
            "evals",
            "dashboard",
            "--evals-dir",
            str(tmp_path),
            "--out-dir",
            str(tmp_path / "out"),
            "--limit",
            "10",
        ]
    )
    assert code == 0
    assert (tmp_path / "out" / "index.html").is_file()
    assert (tmp_path / "out" / "summary.md").is_file()


def test_normalize_unknown_legacy() -> None:
    view = normalize_run_view(
        {
            "run_id": "old",
            "mode": "offline-loop",
            "corpora": [{"id": "c", "wer": 0.2, "pass": True}],
        },
        evals_dir=Path("."),
        enrich_rtf=False,
    )
    assert view["metric_quality"] == "unknown"
    assert view["mean_wer"] == pytest.approx(0.2)


def test_empty_dashboard_banner(tmp_path: Path) -> None:
    (tmp_path / "history").mkdir()
    model = build_dashboard_model(evals_dir=tmp_path)
    md = render_summary_md(model)
    assert "Runs: **0**" in md
    html_doc = render_index_html(model)
    assert "нет прогонов" in html_doc
