"""Live selftest orchestrator — mocked dual-join + ASR."""

from __future__ import annotations

import json
import wave
from pathlib import Path
from unittest.mock import MagicMock, patch

from jazz_scribe.selftest.dual_join import DualJoinResult
from jazz_scribe.selftest.live import (
    estimate_playlist_ms,
    live_timeout_s,
    run_live_selftest,
)
from jazz_scribe.selftest.roles import SCRIBE_DISPLAY_NAME, SPEAKER_DISPLAY_NAME
from jazz_scribe.selftest.scorer import HypothesisUtterance
from jazz_scribe.selftest.tts import write_silence_wav


def _write_tiny_wav(path: Path, *, seconds: float = 0.3) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    rate = 16000
    n = int(rate * seconds)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        # Non-zero samples so RMS gate can pass if used as capture.
        amp = 5000
        frames = b"".join(
            int(amp if (i // 80) % 2 == 0 else -amp).to_bytes(2, "little", signed=True)
            for i in range(n)
        )
        wf.writeframes(frames)
    return path


def _ok_dual_join(capture: Path | None = None) -> DualJoinResult:
    if capture is not None:
        _write_tiny_wav(capture, seconds=1.0)
    return DualJoinResult(
        ok=True,
        roster_names=[SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
        room_created=True,
        raw={
            "ok": True,
            "room_created": True,
            "participants": [SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
            "utteranceMarkers": [
                {"id": "s1", "t0": 1_000, "t1": 1_400},
                {"id": "s2", "t0": 1_500, "t1": 1_900},
                {"id": "s3", "t0": 2_000, "t1": 2_400},
                {"id": "s4", "t0": 2_500, "t1": 2_900},
                {"id": "s5", "t0": 3_000, "t1": 3_400},
            ],
            "scribe": {"remote": [{"captureT0": 900, "maxRms": 0.2}]},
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


def test_live_timeout_scales_with_playlist(monkeypatch) -> None:
    monkeypatch.delenv("JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S", raising=False)
    monkeypatch.delenv("SELFTEST_DUAL_JOIN_TIMEOUT_S", raising=False)
    assert live_timeout_s(5_000) == 120.0
    assert live_timeout_s(60_000) == 150.0
    assert live_timeout_s(900_000) == 900.0


def test_estimate_playlist_ms_uses_wav(tmp_path: Path) -> None:
    from jazz_scribe.selftest.corpus import load_corpus

    corpus = load_corpus("smoke_ru")
    wavs = {}
    for utt in corpus.utterances:
        p = tmp_path / f"{utt.id}.wav"
        write_silence_wav(p, duration_ms=500)
        wavs[utt.id] = p
    ms = estimate_playlist_ms(corpus, wavs)
    # 5 * 500ms audio + pauses from fixture (~1800)
    assert 2500 <= ms <= 6000


def test_live_selftest_pass_with_asr(tmp_path: Path) -> None:
    capture = tmp_path / "out" / "remote_capture.wav"

    def _dj(**kwargs):  # noqa: ANN003
        cap = kwargs.get("capture_wav") or capture
        return _ok_dual_join(cap)

    perfect = [
        HypothesisUtterance(
            text=u.text,
            participant_id=u.speaker,
            participant_name="Спикер (самотест)",
        )
        for u in __import__(
            "jazz_scribe.selftest.corpus", fromlist=["load_corpus"]
        ).load_corpus("smoke_ru").utterances
    ]

    with (
        patch("jazz_scribe.live.ensure_chromium"),
        patch("jazz_scribe.live.resolve_live_paths"),
        patch("jazz_scribe.selftest.live.run_dual_join", side_effect=_dj),
        patch("jazz_scribe.selftest.live.build_asr_engine", return_value=MagicMock()),
        patch(
            "jazz_scribe.selftest.live.hypotheses_from_capture",
            return_value=(perfect, " ".join(h.text for h in perfect)),
        ),
    ):
        report, code = run_live_selftest(
            corpus_id="smoke_ru",
            out_dir=tmp_path / "out",
            asr_profile="balanced",
            tts_provider_name="fixture",
        )
    assert code == 0
    assert report.pass_ is True
    assert report.mode == "live"
    assert report.metrics["wer"] == 0.0
    assert report.metrics["remote_max_rms"] == 0.25
    assert "stage_timings_ms" in report.metrics
    assert report.metrics["stage_timings_ms"]["total_wall_ms"] >= 0
    raw = json.loads((tmp_path / "out" / "selftest-report.json").read_text(encoding="utf-8"))
    assert "stage_timings_ms" in raw["metrics"]
    dumped = json.dumps(raw).lower()
    assert "password_present" in dumped or "password" not in dumped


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
        report, code = run_live_selftest(
            out_dir=tmp_path / "out",
            score_text=False,
            tts_provider_name="fixture",
        )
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
        report, code = run_live_selftest(
            out_dir=tmp_path / "out",
            tts_provider_name="fixture",
        )
    assert code == 2
    assert report.pass_ is False
