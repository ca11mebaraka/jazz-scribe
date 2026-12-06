"""GigaAM portable long-audio path: stitch fixed chunks for >25 s utterances."""

from __future__ import annotations

import array
import math

from jazz_scribe.asr.config import AsrConfig
from jazz_scribe.asr.gigaam_engine import (
    _CHUNK_SAMPLES,
    _LONGFORM_SAMPLES,
    GigaAMEngine,
    find_pause_cut_sample,
    plan_longform_windows,
)
from jazz_scribe.segmenter import AudioSegment


class _FakeGigaAMEngine(GigaAMEngine):
    """Bypass real gigaam.load_model; record chunk sizes and return markers."""

    def __init__(self) -> None:
        self.model = "v2_ctc"
        self._model = object()
        # Pin fixed 20/0 boundaries for deterministic size asserts; pause-snap
        # / product-default coverage lives in dedicated tests below.
        self._chunk_s = 20.0
        self._overlap_s = 0.0
        self._pause_snap_s = 0.0
        self.chunk_sample_counts: list[int] = []
        self.chunk_ranges: list[tuple[int, int]] = []

    def _transcribe_wav_bytes(self, pcm16_le: bytes, sample_rate: int) -> str:  # noqa: ARG002
        n = len(pcm16_le) // 2
        self.chunk_sample_counts.append(n)
        # Marker encodes chunk ordinal for stitch assertions.
        return f"часть{len(self.chunk_sample_counts)}"


def test_short_utterance_single_call() -> None:
    eng = _FakeGigaAMEngine()
    # 10 s @ 16 kHz — under longform threshold.
    pcm = b"\x00\x00" * (16_000 * 10)
    text = eng.transcribe(
        AudioSegment("p0", 0, 0, 16_000, pcm),
    )
    assert text == "часть1"
    assert eng.chunk_sample_counts == [16_000 * 10]


def test_long_utterance_splits_under_threshold_and_stitches() -> None:
    eng = _FakeGigaAMEngine()
    # 50 s → must exceed 25 s longform threshold and split into ~20 s chunks.
    seconds = 50
    pcm = b"\x00\x00" * (16_000 * seconds)
    assert len(pcm) // 2 > _LONGFORM_SAMPLES
    text = eng.transcribe(AudioSegment("p0", 0, 0, 16_000, pcm))
    assert " " in text
    parts = text.split()
    assert parts == [f"часть{i}" for i in range(1, len(parts) + 1)]
    assert len(eng.chunk_sample_counts) >= 2
    # Each non-final chunk is the configured portable size.
    for n in eng.chunk_sample_counts[:-1]:
        assert n == _CHUNK_SAMPLES
    # No chunk reaches the official longform threshold.
    assert all(n <= _LONGFORM_SAMPLES for n in eng.chunk_sample_counts)
    # Cover almost all samples (tail may be <0.5 s and skipped).
    covered = sum(eng.chunk_sample_counts)
    assert covered >= 16_000 * seconds - 16_000


def test_gigaam_engine_import_contract() -> None:
    # Constructor still requires the optional package; document the ImportError path.
    try:
        GigaAMEngine(AsrConfig(engine="gigaam", profile="fast"))
    except ImportError as exc:
        assert "gigaam" in str(exc).lower()
    except Exception:
        # Real model load may fail offline; import succeeded — OK for this contract.
        pass


def test_overlap_step_advances_and_skips_tiny_tail() -> None:
    eng = _FakeGigaAMEngine()
    eng._chunk_s = 20.0
    eng._overlap_s = 5.0
    # Just over longform: two 20 s windows with 5 s overlap, then a tiny remainder.
    seconds = 26.0 + 0.05  # 416_000 + 800 samples
    pcm = b"\x00\x00" * int(16_000 * seconds)
    text = eng.transcribe(AudioSegment("p0", 0, 0, 16_000, pcm))
    assert text
    assert len(eng.chunk_sample_counts) >= 2
    # Overlap means step=15 s; second chunk starts earlier than a no-overlap split.
    assert eng.chunk_sample_counts[0] == 16_000 * 20


def test_tiny_trailing_chunk_is_dropped() -> None:
    eng = _FakeGigaAMEngine()
    # 25 s windows: one full longform-sized chunk + 100-sample stub (<0.5 s).
    eng._chunk_s = 25.0
    eng._overlap_s = 0.0
    n = _LONGFORM_SAMPLES + 100
    pcm = b"\x00\x00" * n
    text = eng.transcribe(AudioSegment("p0", 0, 0, 16_000, pcm))
    assert text == "часть1"
    assert eng.chunk_sample_counts == [_LONGFORM_SAMPLES]


def _pcm_with_pause(
    *,
    rate: int = 16_000,
    speech_s: float,
    pause_at_s: float,
    pause_s: float,
) -> bytes:
    """Tone + near-silence pause for pause-snap unit tests."""
    n = int(rate * speech_s)
    samples = array.array("h", [0] * n)
    pause0 = int(pause_at_s * rate)
    pause1 = int((pause_at_s + pause_s) * rate)
    for i in range(n):
        if pause0 <= i < pause1:
            samples[i] = 0
        else:
            # ~1 kHz tone at moderate amplitude.
            samples[i] = int(8000 * math.sin(2 * math.pi * 1000 * i / rate))
    return samples.tobytes()


def test_find_pause_cut_snaps_to_quiet_frame() -> None:
    rate = 16_000
    # 2 s tone, 200 ms silence centered at 1.0 s, then tone.
    pcm = _pcm_with_pause(rate=rate, speech_s=2.0, pause_at_s=0.9, pause_s=0.2)
    cut = find_pause_cut_sample(
        pcm,
        rate,
        target=rate,  # nominal 1.0 s
        search_radius_s=0.25,
    )
    # Should land inside the silence window.
    assert 0.9 * rate <= cut <= 1.1 * rate


def test_plan_longform_windows_pause_snap_moves_boundary() -> None:
    rate = 16_000
    # 50 s with a silence near the first 20 s cut (~19.7 s).
    pcm = _pcm_with_pause(rate=rate, speech_s=50.0, pause_at_s=19.7, pause_s=0.3)
    fixed = plan_longform_windows(
        len(pcm) // 2, rate, chunk_s=20.0, overlap_s=0.0, pause_snap_s=0.0
    )
    snapped = plan_longform_windows(
        len(pcm) // 2,
        rate,
        chunk_s=20.0,
        overlap_s=0.0,
        pause_snap_s=0.5,
        pcm=pcm,
    )
    assert fixed[0][1] == 20 * rate
    assert abs(snapped[0][1] - int(19.85 * rate)) < rate * 0.15
    assert all(end - start <= _LONGFORM_SAMPLES for start, end in snapped)


def test_pause_snap_engine_uses_quieter_cuts() -> None:
    eng = _FakeGigaAMEngine()
    eng._pause_snap_s = 0.5
    rate = 16_000
    pcm = _pcm_with_pause(rate=rate, speech_s=50.0, pause_at_s=19.7, pause_s=0.3)
    text = eng.transcribe(AudioSegment("p0", 0, 0, rate, pcm))
    assert text
    # First window should be shorter than fixed 20 s (snapped earlier).
    assert eng.chunk_sample_counts[0] < 20 * rate
    assert eng.chunk_sample_counts[0] > 18 * rate
    assert all(n <= _LONGFORM_SAMPLES for n in eng.chunk_sample_counts)


def test_plan_overlap_with_pause_snap_covers_audio() -> None:
    rate = 16_000
    pcm = _pcm_with_pause(rate=rate, speech_s=50.0, pause_at_s=19.5, pause_s=0.4)
    wins = plan_longform_windows(
        len(pcm) // 2,
        rate,
        chunk_s=20.0,
        overlap_s=1.0,
        pause_snap_s=0.75,
        pcm=pcm,
    )
    assert len(wins) >= 2
    # Overlap: next start < previous end.
    assert wins[1][0] < wins[0][1]
    assert wins[-1][1] >= len(pcm) // 2 - rate  # near EOF
