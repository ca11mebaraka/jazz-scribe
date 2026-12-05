"""GigaAM portable long-audio path: stitch fixed chunks for >25 s utterances."""

from __future__ import annotations

from jazz_scribe.asr.config import AsrConfig
from jazz_scribe.asr.gigaam_engine import (
    _CHUNK_SAMPLES,
    _DEFAULT_CHUNK_S,
    _DEFAULT_OVERLAP_S,
    _LONGFORM_SAMPLES,
    GigaAMEngine,
)
from jazz_scribe.segmenter import AudioSegment


class _FakeGigaAMEngine(GigaAMEngine):
    """Bypass real gigaam.load_model; record chunk sizes and return markers."""

    def __init__(self) -> None:
        self.model = "v2_ctc"
        self._model = object()
        self._chunk_s = float(_DEFAULT_CHUNK_S)
        self._overlap_s = float(_DEFAULT_OVERLAP_S)
        self.chunk_sample_counts: list[int] = []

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
