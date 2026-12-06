"""Data durability: mid-write kill, disk full, corrupt media/json, empty/0s/dup ids."""

from __future__ import annotations

import errno
import json
import os
import signal
import wave
from pathlib import Path

import pytest

from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.audio_io import AudioIoError, read_pcm16_wav
from jazz_scribe.errors_ru import disk_full
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline, run_fixture_lines
from jazz_scribe.transport import encode_message
from jazz_scribe.types import MeetingEvent, TranscriptSegment


def test_atomic_meta_write_survives_orphan_tmp(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "atomic-1")
    store.write_meta({"generation": 1, "note": "kept"})
    # Simulate SIGKILL after writing .tmp but before replace: orphan tmp + intact target.
    tmp = store.meta_path.with_name(store.meta_path.name + ".tmp")
    tmp.write_text("{incomplete", encoding="utf-8")
    assert store.read_meta()["generation"] == 1
    # Next successful write replaces atomically and leaves no corrupt target.
    store.write_meta({"generation": 2})
    assert store.read_meta()["generation"] == 2


def test_sigkill_child_mid_append_keeps_prior_lines(tmp_path: Path) -> None:
    """Fork + SIGKILL mid-append: parent still reads flushed prior JSONL rows."""
    if not hasattr(os, "fork"):
        pytest.skip("fork/SIGKILL not available")
    store = MeetingStore(tmp_path, "kill-append")
    store.append_event(MeetingEvent(ts="t0", type="meeting_started", detail={"n": 0}))
    store.append_transcript_segment(
        TranscriptSegment(
            ts_start="t0",
            ts_end="t1",
            participant_id="p1",
            participant_name="Алиса",
            text="сохранённый сегмент",
            engine="mock",
            model="n/a",
        )
    )
    # Child opens jsonl and dies mid-write without fsync of the new bytes.
    path = str(store.events_path)
    pid = os.fork()
    if pid == 0:  # pragma: no cover - child
        with open(path, "a", encoding="utf-8") as fh:
            fh.write('{"ts":"boom","type":"partial"')
            fh.flush()
            os.kill(os.getpid(), signal.SIGKILL)
        os._exit(1)
    _pid, status = os.waitpid(pid, 0)
    assert os.WIFSIGNALED(status)
    assert os.WTERMSIG(status) == signal.SIGKILL
    events = store.read_events()
    assert events and events[0]["type"] == "meeting_started"
    segs = store.read_transcript_segments()
    assert segs and segs[0]["text"] == "сохранённый сегмент"


def test_transcript_md_append_after_truncated_line(tmp_path: Path) -> None:
    """Crash mid-md-write without trailing newline must not fuse utterances."""
    store = MeetingStore(tmp_path, "md-trunc")
    store.transcript_md_path.write_text("[00:00] Алиса: до падения", encoding="utf-8")
    store.append_transcript_segment(
        TranscriptSegment(
            ts_start="t1",
            ts_end="t2",
            participant_id="p2",
            participant_name="Борис",
            text="после падения",
            engine="mock",
            model="n/a",
        )
    )
    text = store.transcript_md_path.read_text(encoding="utf-8")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    assert len(lines) >= 2
    assert "до падения" in lines[0]
    assert "после падения" in lines[1]
    assert "до падения[" not in text


def test_truncated_jsonl_skips_bad_tail(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "trunc-jsonl")
    store.transcript_jsonl_path.write_text(
        json.dumps(
            {
                "ts_start": "a",
                "ts_end": "b",
                "participant_id": "p",
                "participant_name": "A",
                "text": "ok",
                "engine": "mock",
                "model": "n/a",
                "is_partial": False,
            },
            ensure_ascii=False,
        )
        + "\n{\"ts_start\": \"incomplete",
        encoding="utf-8",
    )
    segs = store.read_transcript_segments()
    assert len(segs) == 1
    assert segs[0]["text"] == "ok"


def test_append_after_crash_truncated_jsonl_keeps_new_rows(tmp_path: Path) -> None:
    """SIGKILL mid-append leaves no trailing newline; resume must not fuse records.

    Differs from soft-read-only coverage: the truncated *tail has no* ``\\n``,
    which is what a real mid-write kill looks like before fsync of the newline.
    """
    store = MeetingStore(tmp_path, "trunc-heal")
    store.append_transcript_segment(
        TranscriptSegment(
            ts_start="t0",
            ts_end="t1",
            participant_id="p1",
            participant_name="Алиса",
            text="до падения",
            engine="mock",
            model="n/a",
        )
    )
    store.append_event(MeetingEvent(ts="t0", type="meeting_started", detail={"n": 0}))

    # Crash mid-write: partial UTF-8 JSON with no trailing newline.
    store.transcript_jsonl_path.write_bytes(
        store.transcript_jsonl_path.read_bytes() + b'{"text":"TRUNC'
    )
    store.events_path.write_bytes(
        store.events_path.read_bytes() + b'{"type":"TRUNC'
    )

    store.append_transcript_segment(
        TranscriptSegment(
            ts_start="t2",
            ts_end="t3",
            participant_id="p1",
            participant_name="Алиса",
            text="после падения",
            engine="mock",
            model="n/a",
        )
    )
    store.append_event(
        MeetingEvent(
            ts="t2",
            type="participant_joined",
            participant_id="p2",
            participant_name="Борис",
            detail={},
        )
    )

    texts = [row.get("text") for row in store.read_transcript_segments()]
    assert texts == ["до падения", "после падения"]
    types = [row.get("type") for row in store.read_events()]
    assert "meeting_started" in types
    assert "participant_joined" in types
    # Partial crash tails remain skippable (sealed), not fused into new rows.
    raw_t = store.transcript_jsonl_path.read_text(encoding="utf-8")
    assert raw_t.count("\n") >= 3
    assert '"TRUNC' in raw_t or "TRUNC" in raw_t


def test_corrupt_and_empty_run_meta_soft_load(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "bad-meta")
    store.meta_path.write_text('{"partial":', encoding="utf-8")
    assert store.read_meta() == {}
    store.meta_path.write_text("[]\n", encoding="utf-8")
    assert store.read_meta() == {}
    store.meta_path.write_bytes(b"")
    assert store.read_meta() == {}


def test_disk_full_on_write_meta_raises_clear_oserror(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = MeetingStore(tmp_path, "disk-full")
    store.write_meta({"ok": True})

    def boom_replace(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "replace", boom_replace)
    with pytest.raises(OSError) as ei:
        store.write_meta({"next": True})
    err = disk_full(ei.value, path=str(store.meta_path))
    assert err.code == "disk_full"
    # Prior generation still readable (replace never ran).
    assert store.read_meta().get("ok") is True


def test_corrupt_truncated_and_empty_wav(tmp_path: Path) -> None:
    bad = tmp_path / "cut.wav"
    bad.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")
    with pytest.raises(AudioIoError) as ei:
        read_pcm16_wav(bad)
    assert ei.value.code == "wav_corrupt"

    empty = tmp_path / "empty.wav"
    with wave.open(str(empty), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16_000)
        wf.writeframes(b"")
    with pytest.raises(AudioIoError) as ei2:
        read_pcm16_wav(empty)
    assert ei2.value.code == "wav_empty"


def test_empty_meeting_and_zero_seconds_finish(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "empty-0s")
    store.write_meta({"source": "test", "app_version": "0.1.21"})
    pipe = MeetingPipeline(store, MockAsrEngine(), window_seconds=0.5, async_asr=False)
    # meeting_started → meeting_ended with no PCM = 0 seconds of audio
    pipe.handle_line(
        encode_message(
            "event",
            {"ts": "2026-01-01T00:00:00Z", "type": "meeting_started", "detail": {}},
        )
    )
    pipe.handle_line(
        encode_message(
            "event",
            {"ts": "2026-01-01T00:00:00Z", "type": "meeting_ended", "detail": {}},
        )
    )
    pipe.finish()
    meta = store.read_meta()
    assert meta.get("asr_chunks", 0) == 0
    assert meta.get("asr_errors", 0) == 0
    assert store.transcript_md_path.is_file()


def test_duplicate_meeting_id_reopens_without_losing_data(tmp_path: Path) -> None:
    first = MeetingStore(tmp_path, "same-id:room")
    first.append_event(MeetingEvent(ts="t0", type="meeting_started", detail={"n": 1}))
    first.append_transcript_segment(
        TranscriptSegment(
            ts_start="t0",
            ts_end="t1",
            participant_id="p",
            participant_name="Алиса",
            text="первый проход",
            engine="mock",
            model="n/a",
        )
    )
    # Duplicate id (also with forbidden chars) must sanitize to same folder.
    second = MeetingStore(tmp_path, "same-id:room")
    assert second.meeting_id == first.meeting_id
    assert second.path == first.path
    second.append_event(MeetingEvent(ts="t2", type="note", detail={"n": 2}))
    events = second.read_events()
    assert len(events) >= 2
    assert events[0]["detail"]["n"] == 1
    segs = second.read_transcript_segments()
    assert segs[0]["text"] == "первый проход"


def test_fixture_pipeline_empty_lines_ok(tmp_path: Path) -> None:
    store = run_fixture_lines(
        [],
        meetings_root=tmp_path,
        meeting_id="zero-lines",
        asr=MockAsrEngine(),
        window_seconds=0.5,
    )
    assert store.read_meta().get("source") == "fixture"
    assert store.read_transcript_lines() == []
