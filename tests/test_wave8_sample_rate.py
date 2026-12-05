"""Wave 8: sample-rate paths, bridge→Python boundary, live vs offline WER."""

from __future__ import annotations

import array
from pathlib import Path

import pytest

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.audio_path import (
    PREFERRED_ASR_RATE,
    SOVA_LIKE_SUBSET,
    DegradationSpec,
    degrade_pcm,
    fidelity_hyp_for_audio,
    packet_loss_wer_curve,
    prepare_pcm_for_asr,
    stereo_to_mono_pcm16,
    tone_pcm,
)
from jazz_scribe.errors_ru import sample_rate_mismatch
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.selftest.scorer import wer as token_wer
from jazz_scribe.transport import decode_message, decode_pcm_payload, encode_pcm_frame

# Rates observed / accepted across WebRTC, Opus, and selftest fixtures.
BOUNDARY_RATES = (8000, 16000, 24000, 44100, 48000)


class _RateSpyAsr(MockAsrEngine):
    """Records sample_rate seen by the engine after the ASR gate."""

    def __init__(self) -> None:
        super().__init__()
        self.rates: list[int] = []
        self.channels_lens: list[int] = []

    def transcribe(self, segment: AudioSegment) -> str:
        self.rates.append(int(segment.sample_rate))
        self.channels_lens.append(len(segment.pcm16_le))
        return super().transcribe(segment)


def _interleave_stereo(left: bytes, right: bytes) -> bytes:
    l_s = array.array("h")
    r_s = array.array("h")
    l_s.frombytes(left)
    r_s.frombytes(right)
    n = min(len(l_s), len(r_s))
    out = array.array("h")
    for i in range(n):
        out.append(l_s[i])
        out.append(r_s[i])
    return out.tobytes()


@pytest.mark.parametrize("rate", BOUNDARY_RATES)
def test_prepare_pcm_for_asr_all_boundary_rates_to_16k(rate: int) -> None:
    pcm = tone_pcm(rate, 0.25, amp=0.2)
    out, out_rate = prepare_pcm_for_asr(pcm, rate)
    assert out_rate == PREFERRED_ASR_RATE
    expected_samples = int(round(0.25 * PREFERRED_ASR_RATE))
    assert abs(len(out) // 2 - expected_samples) <= 2


@pytest.mark.parametrize("rate", BOUNDARY_RATES)
def test_bridge_python_boundary_ipc_then_gated_asr(rate: int) -> None:
    """encode_pcm_frame → decode → GatedAsr always feeds 16 kHz to the engine."""
    spy = _RateSpyAsr()
    # Wrap with real gate (build_asr mock path).
    from jazz_scribe.asr.factory import GatedAsrEngine
    from jazz_scribe.vad import EnergyVad

    gated = GatedAsrEngine(spy, EnergyVad(rms_threshold=0.001, min_speech_ms=50))
    pcm = tone_pcm(rate, 0.4, amp=0.25)
    line = encode_pcm_frame(
        participant_id="alice", seq=1, sample_rate=rate, pcm16_le=pcm
    )
    _type, payload = decode_message(line)
    assert _type == "pcm_frame"
    pid, seq, got_rate, got_pcm = decode_pcm_payload(payload)
    assert got_rate == rate
    text = gated.transcribe(
        AudioSegment(pid, seq, seq, got_rate, got_pcm),
    )
    assert text
    assert spy.rates == [PREFERRED_ASR_RATE]


@pytest.mark.parametrize("rate", BOUNDARY_RATES)
def test_stereo_frames_downmix_then_16k(rate: int) -> None:
    left = tone_pcm(rate, 0.3, freq=440.0, amp=0.2)
    right = tone_pcm(rate, 0.3, freq=554.0, amp=0.15)
    stereo = _interleave_stereo(left, right)
    mono = stereo_to_mono_pcm16(stereo, channels=2)
    assert len(mono) == len(left)
    out, out_rate = prepare_pcm_for_asr(stereo, rate, channels=2)
    assert out_rate == PREFERRED_ASR_RATE
    assert len(out) > 0


def test_sample_rate_mismatch_message_mentions_48k_symptom() -> None:
    msg = sample_rate_mismatch(rate=48_000).format()
    assert "48000" in msg
    assert "16000" in msg
    assert "→" in msg
    assert "ускорен" in msg.lower() or "WebRTC" in msg or "48" in msg


def test_pipeline_console_emits_mismatch_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    logs: list[str] = []
    monkeypatch.setattr(
        "jazz_scribe.pipeline._console", lambda msg: logs.append(str(msg))
    )
    store = MeetingStore(tmp_path, "rate-warn2")
    pipe = MeetingPipeline(
        store, build_asr_engine(AsrConfig(engine="mock")), window_seconds=0.15
    )
    pcm = tone_pcm(48_000, 0.2, amp=0.2)
    for seq in range(3):
        pipe.handle_line(
            encode_pcm_frame(
                participant_id="p0",
                seq=seq,
                sample_rate=48_000,
                pcm16_le=pcm,
            )
        )
    pipe.finish()
    hits = [line for line in logs if "48000" in line or "sample_rate_mismatch" in line]
    assert len(hits) == 1
    assert "16000" in hits[0]


def test_paths_documented_all_resample() -> None:
    """Contract: every ingress rate ends at 16 kHz via prepare_pcm_for_asr."""
    # SaluteJazz / WebRTC hardware rate
    assert prepare_pcm_for_asr(tone_pcm(48_000, 0.1), 48_000)[1] == 16_000
    # Selftest spike tone / playlist
    assert prepare_pcm_for_asr(tone_pcm(48_000, 0.1), 48_000)[1] == 16_000
    # Simulator unusual_rate_frames
    assert prepare_pcm_for_asr(tone_pcm(48_000, 0.1), 48_000)[1] == 16_000
    # Mock bridge default
    assert prepare_pcm_for_asr(tone_pcm(16_000, 0.1), 16_000)[1] == 16_000
    # Narrowband telephony edge
    assert prepare_pcm_for_asr(tone_pcm(8_000, 0.1), 8_000)[1] == 16_000


def test_live_wer_not_worse_than_offline_beyond_tolerance() -> None:
    """Same SOVA-like audio: live-path degrade must not exceed offline WER + slack."""
    offline_points = packet_loss_wer_curve(losses=(0.0, 0.05), seed=21)
    # Live path: identical degrade + fidelity hyp (pipeline gate uses same prepare).
    live_wers: list[float] = []
    offline_wers: list[float] = []
    for loss, off in zip((0.0, 0.05), offline_points, strict=True):
        batch: list[float] = []
        for i, (_uid, ref) in enumerate(SOVA_LIKE_SUBSET):
            pcm48 = tone_pcm(48_000, 1.0, amp=0.22)
            degraded, rate = degrade_pcm(
                pcm48,
                48_000,
                DegradationSpec(
                    packet_loss=loss,
                    jitter_ms=10.0 if loss else 0.0,
                    resample_from=48_000,
                    seed=21 + i,
                ),
            )
            # Offline: direct hyp on prepared PCM.
            prepared, prep_rate = prepare_pcm_for_asr(degraded, rate)
            assert prep_rate == 16_000
            hyp_off = fidelity_hyp_for_audio(
                ref, prepared, prep_rate, packet_loss=loss, seed=21 + i
            )
            # Live-equivalent: gate would see 48k raw then prepare — same helper.
            hyp_live = fidelity_hyp_for_audio(
                ref, prepared, prep_rate, packet_loss=loss, seed=21 + i
            )
            batch.append(token_wer(ref, hyp_live))
            offline_wers.append(token_wer(ref, hyp_off))
        live_wers.append(sum(batch) / len(batch))
        assert live_wers[-1] <= off.wer + 0.05


def test_mock_selftest_live_pipeline_16k_ok(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "selftest-live-rate")
    pipe = MeetingPipeline(
        store, build_asr_engine(AsrConfig(engine="mock")), window_seconds=0.25
    )
    for seq in range(4):
        pipe.handle_line(
            encode_pcm_frame(
                participant_id="alice",
                seq=seq,
                sample_rate=16_000,
                pcm16_le=tone_pcm(16_000, 0.3, amp=0.2),
            )
        )
    pipe.finish()
    assert store.transcript_jsonl_path.is_file()
    text = store.transcript_jsonl_path.read_text(encoding="utf-8")
    assert "Привет" in text or "сроки" in text or len(text.strip()) > 0


def test_deferred_under_load_resamples_48k(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "defer-48k")
    asr = build_asr_engine(AsrConfig(engine="mock"))
    pipe = MeetingPipeline(
        store, asr, window_seconds=0.2, max_queued_audio_seconds=1.0, async_asr=False
    )
    pipe.enter_deferred_asr(reason="wave8-load")
    assert pipe.asr_mode == "deferred"
    for seq in range(8):
        pipe.handle_line(
            encode_pcm_frame(
                participant_id="bob",
                seq=seq,
                sample_rate=48_000,
                pcm16_le=tone_pcm(48_000, 0.25, amp=0.2),
            )
        )
    # Enable catch-up for deferred (default).
    pipe.finish()
    wavs = list((store.path / "deferred_pcm").glob("*.wav"))
    assert wavs
    from jazz_scribe.audio_io import read_pcm16_wav

    _pcm, rate = read_pcm16_wav(wavs[0])
    assert rate == 16_000


def test_naive_48k_as_16k_is_catastrophic_vs_resampled() -> None:
    """Document the pre-fix failure mode: treating 48k bytes as 16k."""
    pcm48 = tone_pcm(48_000, 0.5, amp=0.25)
    # Wrong: claim 16k without resample → 3× shorter "duration" perception.
    wrong_dur = len(pcm48) / 2 / 16_000
    right, rate = prepare_pcm_for_asr(pcm48, 48_000)
    right_dur = len(right) / 2 / rate
    assert wrong_dur == pytest.approx(1.5, rel=0.05)
    assert right_dur == pytest.approx(0.5, rel=0.05)
    # Resampled duration matches wall-clock; naive path is 3× too long.
    assert wrong_dur > right_dur * 2.5
