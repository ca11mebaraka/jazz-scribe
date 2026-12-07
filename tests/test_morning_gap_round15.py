"""Round 15: a long pause must close the open utterance."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr.polish import PolishOptions
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.transport import encode_pcm_frame


def _loud_second() -> bytes:
    """1 s of speech at 16 kHz, above the VAD minimum and with no trailing silence."""
    return b"\x00\x40" * 16000


def test_pause_closes_the_open_utterance_before_resume(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "пауза")
    pipe = MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy", polish=False)),
        window_seconds=20.0,
        segment_mode="vad",
        names={"a": "Анна"},
        polish=PolishOptions(enabled=False),
    )
    pipe.handle_line(
        encode_pcm_frame(
            participant_id="a", seq=1, sample_rate=16000, pcm16_le=_loud_second()
        )
    )
    pipe.pause_recording()
    assert pipe.recording_state == "paused"
    assert pipe.segmenter._states["a"].buf == bytearray()
    paused_lines = store.read_transcript_lines()
    assert paused_lines

    pipe.resume_recording()
    assert pipe.recording_state == "recording"
    pipe.handle_line(
        encode_pcm_frame(
            participant_id="a", seq=2, sample_rate=16000, pcm16_le=_loud_second()
        )
    )
    # The second second must not be glued onto the speech from before the pause.
    # A tail shorter than the 30 ms analysis frame sits in carry, not buf.
    held = pipe.segmenter._states["a"]
    assert len(held.buf) + len(held.carry) == 32000
    pipe.finish()
    # Mock ASR repeats the same text, so the second utterance may be deduped.
    # The pause already persisted the first one on its own.
    assert store.read_transcript_lines()[: len(paused_lines)] == paused_lines
