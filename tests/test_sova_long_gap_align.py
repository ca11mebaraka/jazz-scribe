"""Unit tests for long-gap edit alignment + WER watch gate."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from jazz_scribe.selftest.normalize import tokenize

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, rel: str):
    import sys

    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    # Dataclasses need the module registered before exec_module.
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_mod = _load("analyze_sova_long_gap", "scripts/analyze_sova_long_gap.py")
_watch = _load("check_sova_wer_watch", "scripts/check_sova_wer_watch.py")


def test_align_ops_counts_del_ins_sub() -> None:
    ref = tokenize("один два три четыре")
    hyp = tokenize("один два пять")
    ops = _mod.align_ops(ref, hyp)
    kinds = [o.op for o in ops if o.op != "eq"]
    assert "sub" in kinds or "del" in kinds
    assert sum(1 for o in ops if o.op == "eq") >= 2


def test_align_ops_identical() -> None:
    toks = tokenize("привет мир")
    ops = _mod.align_ops(toks, toks)
    assert all(o.op == "eq" for o in ops)
    assert len(ops) == len(toks)


def test_wer_watch_regression_gate() -> None:
    baseline = {
        "pinned_wer": 0.05,
        "max_wer": 0.07,
        "max_delta_wer": 0.015,
    }
    ok, _ = _watch.check_regression(measured_wer=0.052, baseline=baseline)
    assert ok
    bad, msg = _watch.check_regression(measured_wer=0.08, baseline=baseline)
    assert not bad
    assert "max_wer" in msg or "regresses" in msg


def test_wer_watch_baseline_file_present() -> None:
    path = ROOT / "evals" / "baselines" / "sova-gigaam-wer-watch.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["pinned_wer"] <= data["max_wer"]
    assert data["engine"] == "gigaam"
