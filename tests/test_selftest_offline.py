"""Offline selftest eval + thresholds (#75/#79)."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.selftest.offline import run_offline_eval
from jazz_scribe.selftest.thresholds import evaluate_thresholds, thresholds_for

FIX = Path(__file__).resolve().parent / "fixtures" / "selftest"


def test_offline_perfect_hyp_passes(tmp_path: Path) -> None:
    report, code = run_offline_eval(
        corpus_id="smoke_ru",
        fixtures_dir=FIX,
        out_dir=tmp_path / "out",
        use_perfect_hyp=True,
        asr_profile="balanced",
    )
    assert code == 0
    assert report.pass_ is True
    assert report.metrics["wer"] == 0.0
    assert (tmp_path / "out" / "selftest-report.json").is_file()
    assert (tmp_path / "out" / "selftest-report.md").is_file()
    raw = json.loads((tmp_path / "out" / "selftest-report.json").read_text(encoding="utf-8"))
    assert "password" not in json.dumps(raw).lower() or "password_present" in json.dumps(raw)


def test_offline_bad_hyp_fails_thresholds(tmp_path: Path) -> None:
    hyp = tmp_path / "hyp.jsonl"
    # Completely wrong hypotheses → high WER.
    lines = [
        json.dumps(
            {
                "text": "zzz unrelated",
                "participant_id": "speaker_a",
                "participant_name": "Спикер (самотест)",
            },
            ensure_ascii=False,
        )
        for _ in range(5)
    ]
    hyp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    report, code = run_offline_eval(
        corpus_id="smoke_ru",
        fixtures_dir=FIX,
        out_dir=tmp_path / "out",
        hyp_jsonl=hyp,
        asr_profile="quality",
    )
    assert code == 1
    assert report.pass_ is False
    assert report.failed_checks


def test_thresholds_quality_stricter_than_fast() -> None:
    fast = thresholds_for("fast")
    quality = thresholds_for("quality")
    assert quality.max_wer < fast.max_wer
    assert quality.max_cer < fast.max_cer


def test_evaluate_thresholds_remote_rms() -> None:
    thr = thresholds_for("balanced")
    failed = evaluate_thresholds(
        {
            "wer": 0.0,
            "cer": 0.0,
            "attribution_accuracy": 1.0,
            "audio_loss_ratio": 0.0,
            "remote_max_rms": 0.0,
        },
        thr,
        require_audio=True,
    )
    assert any("remote_max_rms" in x for x in failed)


def test_baseline_compare_detects_regression(tmp_path: Path) -> None:
    good_dir = tmp_path / "good"
    bad_dir = tmp_path / "bad"
    run_offline_eval(
        corpus_id="smoke_ru",
        fixtures_dir=FIX,
        out_dir=good_dir,
        use_perfect_hyp=True,
    )
    hyp = tmp_path / "hyp.jsonl"
    hyp.write_text(
        "\n".join(
            json.dumps(
                {
                    "text": "полный мусор",
                    "participant_id": "speaker_a",
                    "participant_name": "Спикер (самотест)",
                },
                ensure_ascii=False,
            )
            for _ in range(5)
        )
        + "\n",
        encoding="utf-8",
    )
    report, code = run_offline_eval(
        corpus_id="smoke_ru",
        fixtures_dir=FIX,
        out_dir=bad_dir,
        hyp_jsonl=hyp,
        baseline_path=good_dir / "selftest-report.json",
        asr_profile="balanced",
    )
    assert code == 1
    assert report.baseline_compare is not None
    assert report.baseline_compare.get("ok") is False
