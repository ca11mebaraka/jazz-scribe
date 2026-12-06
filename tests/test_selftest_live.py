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


def test_live_selftest_pass_with_asr(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("JAZZ_SDK_KEY", "test-key-not-real")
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

    asr_mock = MagicMock()
    asr_mock.name = "gigaam"
    asr_mock.model = "v2_rnnt"
    with (
        patch("jazz_scribe.live.ensure_chromium"),
        patch("jazz_scribe.live.resolve_live_paths"),
        patch("jazz_scribe.selftest.live.run_dual_join", side_effect=_dj),
        patch("jazz_scribe.selftest.live.build_asr_engine", return_value=asr_mock),
        patch(
            "jazz_scribe.selftest.live.hypotheses_from_capture",
            return_value=(perfect, " ".join(h.text for h in perfect)),
        ),
    ):
        report, code = run_live_selftest(
            corpus_id="smoke_ru",
            out_dir=tmp_path / "out",
            asr_profile="balanced",
            asr_engine_name="auto",
            tts_provider_name="fixture",
        )
    assert code == 0
    assert report.pass_ is True
    assert report.mode == "live"
    assert report.asr_engine == "gigaam/v2_rnnt"
    assert "gigaam" in report.asr_engine
    assert "v2_rnnt" in report.asr_engine
    assert report.app_version
    assert report.metrics["wer"] == 0.0
    assert report.metrics["remote_max_rms"] == 0.25
    assert "stage_timings_ms" in report.metrics
    assert report.metrics["stage_timings_ms"]["total_wall_ms"] >= 0
    # Windows user scenario: smoke_ru has five utterances; all must score.
    assert len(report.utterances) == 5
    assert all(u.get("aligned") is True for u in report.utterances)
    raw = json.loads((tmp_path / "out" / "selftest-report.json").read_text(encoding="utf-8"))
    assert raw["asr_engine"] == "gigaam/v2_rnnt"
    assert raw["app_version"]
    assert "stage_timings_ms" in raw["metrics"]
    dumped = json.dumps(raw).lower()
    assert "password_present" in dumped or "password" not in dumped


def test_live_selftest_fail_silent_remote(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("JAZZ_SDK_KEY", "test-key-not-real")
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


def test_hypotheses_from_capture_no_overconsume_drift() -> None:
    """Exact-length carve: full ASR WER 0 must not empty a middle utterance."""
    from jazz_scribe.selftest.corpus import load_corpus
    from jazz_scribe.selftest.live import hypotheses_from_capture
    from jazz_scribe.selftest.offline import refs_from_corpus, speaker_map_from_corpus
    from jazz_scribe.selftest.scorer import score_transcript, wer

    corpus = load_corpus("smoke_ru")
    smap = speaker_map_from_corpus(corpus)
    # Customer 0.1.19 live: concat ASR matched refs, but old carve used end=n+2
    # and emptied s3 (attr=False false-positive).
    full = " ".join(u.text for u in corpus.utterances)
    assert wer(full, full) == 0.0

    class _FakeAsr:
        pass

    with patch(
        "jazz_scribe.selftest.live._whisper_segment_texts",
        return_value=[full],
    ):
        hyps, got_full = hypotheses_from_capture(
            corpus=corpus,
            capture_wav=Path("unused.wav"),
            markers=[],
            asr=_FakeAsr(),
            smap=smap,
            out_dir=Path("."),
            capture_t0_ms=None,
        )
    assert got_full == full
    assert all(h.text.strip() for h in hyps)
    assert len(hyps) == len(corpus.utterances)
    # s3 must not be empty / unaligned after carve.
    score = score_transcript(refs_from_corpus(corpus), hyps, speaker_map=smap)
    assert score.utterances[2].ref_id == "s3"
    assert score.utterances[2].hyp_text.strip()
    assert score.utterances[2].aligned is True
    assert score.utterances[2].attribution_ok is True
    assert score.wer == 0.0
    # Top-level live gate uses concat; per-utt mean should agree when carve is exact.
    assert sum(u.wer for u in score.utterances) / len(score.utterances) == 0.0


def test_live_selftest_report_includes_aligned(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("JAZZ_SDK_KEY", "test-key-not-real")
    capture = tmp_path / "out" / "remote_capture.wav"

    def _dj(**kwargs):  # noqa: ANN003
        return _ok_dual_join(kwargs.get("capture_wav") or capture)

    corpus_mod = __import__("jazz_scribe.selftest.corpus", fromlist=["load_corpus"])
    perfect = [
        HypothesisUtterance(
            text=u.text,
            participant_id=u.speaker,
            participant_name="Спикер (самотест)",
        )
        for u in corpus_mod.load_corpus("smoke_ru").utterances
    ]
    asr_mock = MagicMock()
    asr_mock.name = "faster_whisper"
    asr_mock.model = "medium"
    with (
        patch("jazz_scribe.live.ensure_chromium"),
        patch("jazz_scribe.live.resolve_live_paths"),
        patch("jazz_scribe.selftest.live.run_dual_join", side_effect=_dj),
        patch("jazz_scribe.selftest.live.build_asr_engine", return_value=asr_mock),
        patch(
            "jazz_scribe.selftest.live.hypotheses_from_capture",
            return_value=(perfect, " ".join(h.text for h in perfect)),
        ),
    ):
        report, code = run_live_selftest(
            corpus_id="smoke_ru",
            out_dir=tmp_path / "out",
            asr_profile="balanced",
            asr_engine_name="faster_whisper",
            tts_provider_name="fixture",
        )
    assert code == 0
    assert report.asr_engine == "faster_whisper/medium"
    assert report.utterances
    assert all("aligned" in u for u in report.utterances)
    assert all(u["aligned"] is True for u in report.utterances)


def test_live_selftest_missing_secrets_exit_2(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("JAZZ_SDK_KEY", raising=False)
    monkeypatch.delenv("JAZZ_SDK_KEY_FILE", raising=False)
    home = tmp_path / "home"
    home.mkdir()
    with (
        patch("jazz_scribe.live.ensure_chromium") as chromium,
        patch("jazz_scribe.selftest.live.run_dual_join") as dual_join,
    ):
        report, code = run_live_selftest(
            out_dir=tmp_path / "out",
            app_home=home,
            tts_provider_name="fixture",
        )
    assert code == 2
    assert report.pass_ is False
    chromium.assert_not_called()
    dual_join.assert_not_called()
    assert any("JAZZ_SDK_KEY missing" in item for item in report.failed_checks)
    raw = json.loads((tmp_path / "out" / "selftest-report.json").read_text(encoding="utf-8"))
    dumped = json.dumps(raw)
    assert "test-key" not in dumped
    assert "JAZZ_SDK_KEY missing" in dumped


def test_live_selftest_dotenv_key_reaches_chromium(tmp_path: Path, monkeypatch) -> None:
    """A key that lives only in app_home/.env is honored and never written out."""
    monkeypatch.delenv("JAZZ_SDK_KEY", raising=False)
    monkeypatch.delenv("JAZZ_SDK_KEY_FILE", raising=False)
    home = tmp_path / "home"
    home.mkdir()
    (home / ".env").write_text("JAZZ_SDK_KEY=test-key-not-real\n", encoding="utf-8")
    with patch("jazz_scribe.live.ensure_chromium", side_effect=RuntimeError("no-browser")):
        report, code = run_live_selftest(
            out_dir=tmp_path / "out",
            app_home=home,
            tts_provider_name="fixture",
        )
    assert code == 2
    assert any("chromium" in item for item in report.failed_checks)
    dumped = (tmp_path / "out" / "selftest-report.json").read_text(encoding="utf-8")
    assert "test-key-not-real" not in dumped


def test_live_selftest_missing_key_file_skips_chromium(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("JAZZ_SDK_KEY", raising=False)
    missing = tmp_path / "no-such-key.txt"
    monkeypatch.setenv("JAZZ_SDK_KEY_FILE", str(missing))
    home = tmp_path / "home"
    home.mkdir()
    with patch("jazz_scribe.live.ensure_chromium") as chromium:
        report, code = run_live_selftest(
            out_dir=tmp_path / "out",
            app_home=home,
            tts_provider_name="fixture",
        )
    assert code == 2
    chromium.assert_not_called()
    assert any("JAZZ_SDK_KEY missing" in item for item in report.failed_checks)
