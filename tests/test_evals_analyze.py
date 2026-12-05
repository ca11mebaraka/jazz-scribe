"""Eval analysis + promote/rollback (#108 PR D)."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.selftest.evals_analyze import (
    apply_promote_rollback,
    classify_error_tags,
    golden_failed,
    hypotheses_from_classes,
    rank_worst_corpora,
    target_tier_passed,
)
from jazz_scribe.selftest.evals_loop import (
    CorpusRunResult,
    EvalsLoopResult,
    EvalsState,
    run_evals_loop,
)

FIX = Path(__file__).resolve().parent / "fixtures" / "selftest"


def _result(
    corpora: list[CorpusRunResult],
    *,
    target_tier: int = 0,
    pass_: bool = True,
) -> EvalsLoopResult:
    return EvalsLoopResult(
        run_id="t1",
        started_at="2026-12-05T00:00:00Z",
        ended_at="2026-12-05T00:01:00Z",
        mode="offline-loop",
        target_tier=target_tier,
        asr_profile="balanced",
        perfect_hyp=True,
        live_skipped=True,
        live_note=None,
        corpora=corpora,
        pass_=pass_,
        app_version="0.1.16",
    )


def test_promote_after_n_streaks() -> None:
    state = EvalsState(target_tier=0, streak_pass=2, promote_after_n=3)
    corpora = [
        CorpusRunResult("smoke_ru", 0, True, ["clean"], True, 0.0, 0.0),
    ]
    result = _result(corpora, target_tier=0)
    assert target_tier_passed(result, 0)
    new_state, event = apply_promote_rollback(state, result, analysis_ok=True)
    assert new_state.target_tier == 1
    assert new_state.streak_pass == 0
    assert event is not None and event.startswith("promote")


def test_rollback_on_golden_fail() -> None:
    state = EvalsState(target_tier=2, streak_pass=2, promote_after_n=3)
    corpora = [
        CorpusRunResult("smoke_ru", 0, True, ["clean"], False, 0.5, 0.3),
        CorpusRunResult("hard_terms_ru", 2, False, ["it"], True, 0.1, 0.05),
    ]
    result = _result(corpora, target_tier=2, pass_=False)
    assert golden_failed(result)
    new_state, event = apply_promote_rollback(state, result, analysis_ok=True)
    assert new_state.target_tier == 1
    assert new_state.streak_pass == 0
    assert event is not None and "rollback" in event


def test_rollback_on_analysis_regression() -> None:
    state = EvalsState(target_tier=1, streak_pass=1, promote_after_n=3)
    corpora = [
        CorpusRunResult("smoke_ru", 0, True, ["clean"], True, 0.0, 0.0),
        CorpusRunResult("meeting_ru", 1, True, ["numbers"], True, 0.0, 0.0),
    ]
    result = _result(corpora, target_tier=1)
    new_state, event = apply_promote_rollback(state, result, analysis_ok=False)
    assert new_state.target_tier == 0
    assert "rollback" in (event or "")


def test_error_classes_and_hypotheses() -> None:
    corpora = [
        CorpusRunResult("a", 1, False, ["numbers", "dates"], False, 0.4, 0.2),
        CorpusRunResult("b", 2, False, ["abbr", "it"], False, 0.5, 0.3),
        CorpusRunResult("c", 0, True, ["clean"], True, 0.0, 0.0),
    ]
    classes = classify_error_tags(corpora)
    assert classes.get("numbers", 0) >= 1
    hyps = hypotheses_from_classes(classes)
    assert hyps
    worst = rank_worst_corpora(corpora, top_n=2)
    assert worst[0]["corpus_id"] in {"a", "b"}


def test_loop_with_analyze_updates_streak(tmp_path: Path) -> None:
    ed = tmp_path / "evals"
    state = EvalsState(target_tier=0, streak_pass=0, promote_after_n=2)
    state.save(ed / "state.json")
    _r1, code1, a1 = run_evals_loop(
        evals_dir=ed,
        fixtures_dir=FIX,
        smoke=True,
        analyze=True,
        update_state=True,
    )
    assert code1 == 0
    assert a1 is not None
    st1 = EvalsState.load(ed / "state.json")
    assert st1.streak_pass == 1
    _r2, code2, a2 = run_evals_loop(
        evals_dir=ed,
        fixtures_dir=FIX,
        smoke=True,
        analyze=True,
        update_state=True,
    )
    assert code2 == 0
    assert a2 is not None
    st2 = EvalsState.load(ed / "state.json")
    # After 2 green smokes with promote_after_n=2 → promote to tier 1
    assert st2.target_tier == 1
    assert (ed / "reports" / f"{_r2.run_id}-analysis.md").is_file()
