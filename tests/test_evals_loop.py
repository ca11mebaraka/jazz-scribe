"""Eval loop runner: history, reports, smoke path (#108 PR C)."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.selftest.evals_loop import (
    EvalsState,
    run_evals_loop,
    smoke_perfect_ok,
)

FIX = Path(__file__).resolve().parent / "fixtures" / "selftest"


def test_smoke_perfect_ok() -> None:
    assert smoke_perfect_ok(FIX) is True


def test_evals_loop_smoke_writes_history_and_report(tmp_path: Path) -> None:
    ed = tmp_path / "evals"
    (ed / "history").mkdir(parents=True)
    state = EvalsState(target_tier=0, asr_profile="balanced")
    state.save(ed / "state.json")

    result, code, _analysis = run_evals_loop(
        evals_dir=ed,
        fixtures_dir=FIX,
        smoke=True,
        perfect_hyp=True,
        update_state=True,
    )
    assert code == 0
    assert result.pass_ is True
    assert result.mode == "smoke"
    assert result.corpora
    assert all(c.tier == 0 for c in result.corpora)
    hist = ed / "history" / "runs.jsonl"
    assert hist.is_file()
    line = hist.read_text(encoding="utf-8").strip().splitlines()[-1]
    rec = json.loads(line)
    assert rec["run_id"] == result.run_id
    assert rec["pass"] is True
    assert rec.get("history_schema_version") == 2
    assert rec.get("metric_quality") == "synthetic"
    assert "mean_wer" in rec
    assert (ed / "reports" / f"{result.run_id}.md").is_file()
    saved = EvalsState.load(ed / "state.json")
    assert saved.last_run_id == result.run_id


def test_evals_loop_max_tier_includes_meeting(tmp_path: Path) -> None:
    ed = tmp_path / "evals"
    result, code, _analysis = run_evals_loop(
        evals_dir=ed,
        fixtures_dir=FIX,
        max_tier=1,
        smoke=False,
        perfect_hyp=True,
        update_state=False,
    )
    assert code == 0
    ids = {c.corpus_id for c in result.corpora}
    assert "smoke_ru" in ids
    assert "meeting_ru" in ids
    assert "hard_terms_ru" not in ids


def test_evals_state_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    s = EvalsState(target_tier=2, streak_pass=1, promote_after_n=3)
    s.save(path)
    loaded = EvalsState.load(path)
    assert loaded.target_tier == 2
    assert loaded.streak_pass == 1
