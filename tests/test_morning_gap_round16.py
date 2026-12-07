"""Round 16: a full disk must not drop the rest of the recording."""

from __future__ import annotations

import errno
from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr.polish import PolishOptions
from jazz_scribe.audio_path import tone_pcm
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.transport import encode_message, encode_pcm_frame


def _pipe(store: MeetingStore, *, async_asr: bool) -> MeetingPipeline:
    return MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy", polish=False)),
        window_seconds=0.5,
        segment_mode="fixed",
        names={"a": "Анна"},
        polish=PolishOptions(enabled=False),
        async_asr=async_asr,
    )


def _half_second(seq: int) -> bytes:
    return encode_pcm_frame(
        participant_id="a",
        seq=seq,
        sample_rate=16_000,
        pcm16_le=tone_pcm(16_000, 0.5, amp=0.4),
    )


def _join(pid: str, name: str) -> bytes:
    return encode_message(
        "event",
        {
            "ts": "2026-12-07T08:00:00Z",
            "type": "participant_joined",
            "participant_id": pid,
            "participant_name": name,
        },
    )


def test_full_disk_on_transcript_keeps_the_next_utterance(tmp_path: Path, capsys) -> None:
    store = MeetingStore(tmp_path, "диск")
    real = store.append_transcript_segment
    calls = {"n": 0}

    def wrapped(segment):  # type: ignore[no-untyped-def]
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(segment)

    store.append_transcript_segment = wrapped  # type: ignore[method-assign]
    pipe = _pipe(store, async_asr=True)
    pipe.handle_line(_half_second(1))
    pipe.handle_line(_half_second(2))
    pipe.finish()

    assert calls["n"] == 2
    assert pipe._asr_worker_abandoned is False
    lines = store.read_transcript_lines()
    assert lines
    assert "Анна" in lines[-1]
    assert "disk_full" in capsys.readouterr().err


def test_unwritable_join_does_not_drop_the_next_participant(tmp_path: Path, capsys) -> None:
    store = MeetingStore(tmp_path, "права")
    real = store.save_participants
    calls = {"n": 0}

    def wrapped(participants):  # type: ignore[no-untyped-def]
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError(errno.EACCES, "Permission denied")
        return real(participants)

    store.save_participants = wrapped  # type: ignore[method-assign]
    pipe = _pipe(store, async_asr=False)
    pipe.handle_line(_join("a", "Анна"))
    pipe.handle_line(_join("b", "Борис"))
    pipe.finish()

    assert calls["n"] == 2
    ids = [row["id"] for row in store.read_participants_raw()]
    assert ids == ["a", "b"]
    assert "path_not_writable" in capsys.readouterr().err
