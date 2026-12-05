"""Evals runner edges: history parse, promote/rollback streak, config, corrupt files.

Does not change scoring/metric formulas — only runner/state/config plumbing.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from jazz_scribe.cli import main
from jazz_scribe.selftest.evals_analyze import (
    AnalysisResult,
    apply_promote_rollback,
    compare_with_previous_history,
    load_history_records,
    write_analysis_md,
)
from jazz_scribe.selftest.evals_config import (
    load_evals_config,
    thresholds_for_corpus_utterance,
)
from jazz_scribe.selftest.evals_hillclimb import run_hillclimb
from jazz_scribe.selftest.evals_loop import (
    CorpusRunResult,
    EvalsLoopResult,
    EvalsState,
    append_history,
)

FIX = Path(__file__).resolve().parent / "fixtures" / "selftest"


def _result(
    corpora: list[CorpusRunResult],
    *,
    target_tier: int = 0,
    pass_: bool = True,
    mode: str = "offline-loop",
    run_id: str = "cur",
) -> EvalsLoopResult:
    return EvalsLoopResult(
        run_id=run_id,
        started_at="2026-12-05T00:00:00Z",
        ended_at="2026-12-05T00:01:00Z",
        mode=mode,
        target_tier=target_tier,
        asr_profile="balanced",
        perfect_hyp=True,
        live_skipped=True,
        live_note=None,
        corpora=corpora,
        pass_=pass_,
        app_version="0.1.21",
    )


def test_load_history_skips_corrupt_and_blank_lines(tmp_path: Path) -> None:
    path = tmp_path / "runs.jsonl"
    path.write_text(
        "\n".join(
            [
                "",
                "{not-json",
                json.dumps({"run_id": "a", "mode": "smoke", "pass": True}),
                "   ",
                json.dumps({"run_id": "b", "mode": "smoke", "pass": False}),
                "{",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    recs = load_history_records(path, limit=20)
    assert [r["run_id"] for r in recs] == ["a", "b"]


def test_load_history_missing_file_returns_empty(tmp_path: Path) -> None:
    assert load_history_records(tmp_path / "missing.jsonl") == []


def test_compare_history_detects_wer_regression() -> None:
    prev = {
        "run_id": "old",
        "mode": "offline-loop",
        "corpora": [{"wer": 0.05}, {"wer": 0.05}],
    }
    current = _result(
        [CorpusRunResult("smoke_ru", 0, True, ["clean"], True, 0.20, 0.1)],
        mode="offline-loop",
        run_id="new",
    )
    cmp_ = compare_with_previous_history(current, [prev], wer_regress_tol=0.05)
    assert cmp_["ok"] is False
    assert cmp_["previous_run_id"] == "old"
    assert any("mean_wer" in r for r in cmp_["regressions"])


def test_compare_history_skips_other_mode_and_self() -> None:
    history = [
        {"run_id": "live1", "mode": "live", "corpora": [{"wer": 0.9}]},
        {"run_id": "cur", "mode": "smoke", "corpora": [{"wer": 0.0}]},
    ]
    current = _result(
        [CorpusRunResult("smoke_ru", 0, True, ["clean"], True, 0.0, 0.0)],
        mode="smoke",
        run_id="cur",
    )
    cmp_ = compare_with_previous_history(current, history)
    assert cmp_["ok"] is True
    assert cmp_.get("note") == "no prior history"


def test_promote_streak_increments_without_promote() -> None:
    state = EvalsState(target_tier=0, streak_pass=0, promote_after_n=3)
    corpora = [CorpusRunResult("smoke_ru", 0, True, ["clean"], True, 0.0, 0.0)]
    result = _result(corpora, target_tier=0)
    new_state, event = apply_promote_rollback(state, result, analysis_ok=True)
    assert new_state.target_tier == 0
    assert new_state.streak_pass == 1
    assert event == "streak_pass=1/3"


def test_promote_capped_at_max_tier() -> None:
    state = EvalsState(target_tier=4, streak_pass=2, promote_after_n=3)
    corpora = [CorpusRunResult("x", 4, False, ["two_spk"], True, 0.1, 0.05)]
    result = _result(corpora, target_tier=4)
    new_state, event = apply_promote_rollback(state, result, analysis_ok=True, max_tier=4)
    assert new_state.target_tier == 4
    assert new_state.streak_pass == 0
    assert event is not None and "capped" in event


def test_streak_reset_when_tier_not_green() -> None:
    state = EvalsState(target_tier=1, streak_pass=2, promote_after_n=3)
    corpora = [
        # Golden still green (no rollback); non-golden at target tier fails → streak reset.
        CorpusRunResult("smoke_ru", 0, True, ["clean"], True, 0.0, 0.0),
        CorpusRunResult("meeting_ru", 1, False, ["numbers"], False, 0.5, 0.3),
    ]
    result = _result(corpora, target_tier=1, pass_=False)
    new_state, event = apply_promote_rollback(state, result, analysis_ok=True)
    assert new_state.target_tier == 1
    assert new_state.streak_pass == 0
    assert "streak reset" in (event or "")


def test_evals_config_from_repo_toml() -> None:
    cfg = load_evals_config()
    assert cfg.promote_after_n == 3
    assert cfg.default_asr_profile == "balanced"
    t0 = cfg.tier(0)
    assert t0.max_wer == pytest.approx(0.35)
    assert t0.max_cer == pytest.approx(0.20)


def test_evals_config_custom_toml_and_thresholds(tmp_path: Path) -> None:
    path = tmp_path / "evals.toml"
    path.write_text(
        "\n".join(
            [
                "promote_after_n = 5",
                'default_asr_profile = "fast"',
                "[tier.0]",
                "max_wer = 0.11",
                "max_cer = 0.07",
                'description = "custom"',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    cfg = load_evals_config(path)
    assert cfg.promote_after_n == 5
    assert cfg.default_asr_profile == "fast"
    assert cfg.tier(0).max_wer == pytest.approx(0.11)
    # utterance override wins
    wer, cer = thresholds_for_corpus_utterance(
        0,
        utterance_max_wer=0.01,
        utterance_max_cer=None,
        corpus_max_wer=0.09,
        corpus_max_cer=0.08,
        config=cfg,
    )
    assert wer == pytest.approx(0.01)
    assert cer == pytest.approx(0.08)
    # missing tier falls back
    assert cfg.tier(99).max_wer == pytest.approx(0.40)


def test_evals_config_missing_file_uses_defaults(tmp_path: Path) -> None:
    cfg = load_evals_config(tmp_path / "nope.toml")
    assert cfg.promote_after_n == 3
    assert 0 in (cfg.tiers or {})


def test_evals_state_corrupt_json_returns_defaults(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    path.write_text("{broken", encoding="utf-8")
    st = EvalsState.load(path)
    assert st.target_tier == 0
    assert st.streak_pass == 0


def test_append_history_and_cli_status(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ed = tmp_path / "evals"
    hist = ed / "history" / "runs.jsonl"
    append_history(hist, {"run_id": "r1", "pass": True, "mode": "smoke"})
    assert hist.is_file()
    state = EvalsState(target_tier=2, streak_pass=1, promote_after_n=3, last_run_id="r1")
    state.save(ed / "state.json")
    code = main(["evals", "status", "--evals-dir", str(ed)])
    assert code == 0
    out = capsys.readouterr().out
    assert "target_tier=2" in out
    assert "streak=1/3" in out
    assert "last_run=r1" in out


def test_write_analysis_md_smoke(tmp_path: Path) -> None:
    path = tmp_path / "a.md"
    write_analysis_md(
        AnalysisResult(
            ok=True,
            regressions=[],
            worst_corpora=[
                {
                    "corpus_id": "smoke_ru",
                    "tier": 0,
                    "wer": 0.0,
                    "pass": True,
                    "tags": [],
                }
            ],
            error_classes={},
            hypotheses=["ok"],
            promote_event="streak_pass=1/3",
        ),
        path,
    )
    body = path.read_text(encoding="utf-8")
    assert "Eval analysis" in body
    assert "smoke_ru" in body


def test_hillclimb_yo_lever_writes_artifacts(tmp_path: Path) -> None:
    out = tmp_path / "hc-yo"
    result = run_hillclimb(
        lever_name="yo_to_ye",
        max_tier=0,
        fixtures_dir=FIX,
        min_improvement=0.001,
        out_dir=out,
    )
    assert result.lever == "yo_to_ye"
    assert result.golden_ok is True
    assert (out / "hillclimb.json").is_file()
    assert (out / "hillclimb-pr.md").is_file()
