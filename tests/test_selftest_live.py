"""Live selftest orchestrator (#76) — mocked dual-join."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from jazz_scribe.selftest.dual_join import DualJoinResult
from jazz_scribe.selftest.live import run_live_selftest
from jazz_scribe.selftest.roles import SCRIBE_DISPLAY_NAME, SPEAKER_DISPLAY_NAME


def _ok_dual_join() -> DualJoinResult:
    return DualJoinResult(
        ok=True,
        roster_names=[SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
        room_created=True,
        raw={
            "ok": True,
            "room_created": True,
            "participants": [SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
            "metrics": {
                "remoteMaxRms": 0.25,
                "latencyToFirstEnergyMs": 2100,
                "speakerLocalMaxRms": 0.24,
                "remoteTracks": 1,
                "rosterSpeakerSeen": True,
            },
        },
        exit_code=0,
    )


def test_live_selftest_pass_with_energy(tmp_path: Path) -> None:
    with (
        patch("jazz_scribe.live.ensure_chromium"),
        patch("jazz_scribe.live.resolve_live_paths"),
        patch("jazz_scribe.selftest.live.run_dual_join", return_value=_ok_dual_join()),
    ):
        report, code = run_live_selftest(
            corpus_id="smoke_ru",
            out_dir=tmp_path / "out",
            asr_profile="balanced",
        )
    assert code == 0
    assert report.pass_ is True
    assert report.mode == "live"
    assert report.metrics["remote_max_rms"] == 0.25
    assert report.metrics["audio_loss_ratio"] == 0.0
    assert (tmp_path / "out" / "selftest-report.json").is_file()
    raw = json.loads((tmp_path / "out" / "selftest-report.json").read_text(encoding="utf-8"))
    assert "password" not in json.dumps(raw).lower() or "password_present" in json.dumps(raw)


def test_live_selftest_fail_silent_remote(tmp_path: Path) -> None:
    silent = DualJoinResult(
        ok=True,
        roster_names=[SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
        room_created=True,
        raw={"ok": True, "metrics": {"remoteMaxRms": 0.0, "latencyToFirstEnergyMs": None}},
        exit_code=0,
    )
    with (
        patch("jazz_scribe.live.ensure_chromium"),
        patch("jazz_scribe.live.resolve_live_paths"),
        patch("jazz_scribe.selftest.live.run_dual_join", return_value=silent),
    ):
        report, code = run_live_selftest(out_dir=tmp_path / "out")
    assert code == 1
    assert report.pass_ is False
    assert any("remote_max_rms" in x or "audio_loss" in x for x in report.failed_checks)


def test_live_selftest_missing_secrets_exit_2(tmp_path: Path) -> None:
    missing = DualJoinResult(
        ok=False,
        roster_names=[],
        room_created=False,
        raw={"ok": False, "missing": ["JAZZ_SDK_KEY"]},
        exit_code=2,
    )
    with (
        patch("jazz_scribe.live.ensure_chromium"),
        patch("jazz_scribe.live.resolve_live_paths"),
        patch("jazz_scribe.selftest.live.run_dual_join", return_value=missing),
    ):
        report, code = run_live_selftest(out_dir=tmp_path / "out")
    assert code == 2
    assert report.pass_ is False
