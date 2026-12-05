"""Failure paths: bridge crash resume, corrupt meta, disk-full WAV, Ctrl+C protocol."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr.gigaam_engine import GigaAMEngine
from jazz_scribe.cli import _write_protocol
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline, run_fixture_lines
from jazz_scribe.simulator import build_demo_meeting_lines, run_long_meeting_emulation
from jazz_scribe.transport import encode_message, encode_pcm_frame


def _tone(n_samples: int = 16_000) -> bytes:
    # Simple silence-ish PCM (zeros) — mock ASR still returns text by duration.
    return b"\x00\x00" * n_samples


def test_resume_same_meeting_folder_appends_without_wipe(tmp_path: Path) -> None:
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    mid = "resume-meet-1"
    first = run_long_meeting_emulation(
        meetings_root=tmp_path,
        meeting_id=mid,
        asr=asr,
        speakers=2,
        meeting_minutes=30,
        audio_budget_minutes=0.2,
        long_utterance_seconds=26,
        window_seconds=2.0,
        resume=False,
        async_asr=False,
    )
    store = MeetingStore(tmp_path, mid)
    before_md = store.transcript_md_path.read_text(encoding="utf-8")
    before_events = store.events_path.read_bytes()
    assert before_events  # partial session artifacts exist

    second = run_long_meeting_emulation(
        meetings_root=tmp_path,
        meeting_id=mid,
        asr=asr,
        speakers=2,
        meeting_minutes=30,
        audio_budget_minutes=0.2,
        long_utterance_seconds=26,
        window_seconds=2.0,
        resume=True,
        async_asr=False,
    )
    after_md = store.transcript_md_path.read_text(encoding="utf-8")
    after_events = store.events_path.read_bytes()
    # Prior content preserved (prefix), new data appended.
    assert after_md.startswith(before_md) or before_md in after_md
    assert len(after_events) >= len(before_events)
    assert first["meeting_id"] == second["meeting_id"] == mid


def test_corrupt_truncated_run_meta_recovered_on_finish(tmp_path: Path) -> None:
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    store = MeetingStore(tmp_path, "meta-corrupt")
    # Truncated / invalid JSON left by a crash mid-write.
    store.meta_path.write_text('{"source": "live", "asr": "moc', encoding="utf-8")
    pipeline = MeetingPipeline(store, asr, window_seconds=1.0, async_asr=False)
    for line in build_demo_meeting_lines(chunk_seconds=0.25)[:8]:
        pipeline.handle_line(line)
    pipeline.finish()
    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert meta.get("_meta_recovered") is True or "asr_chunks" in meta
    assert "asr_chunks" in meta
    assert meta.get("median_rtf") is not None or meta.get("asr_chunks") is not None


def test_disk_full_on_gigaam_wav_keeps_pipeline_alive(tmp_path: Path) -> None:
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    store = MeetingStore(tmp_path, "disk-full-wav")
    pipeline = MeetingPipeline(store, asr, window_seconds=0.5, async_asr=False)

    # Patch the mock path is not GigaAM — exercise OSError via a fake engine.
    class BoomAsr:
        name = "gigaam"
        model = "v2_ctc"
        cpu_threads = 1

        def transcribe(self, segment):  # noqa: ANN001
            raise OSError(28, "No space left on device")

    pipeline.asr = BoomAsr()  # type: ignore[assignment]
    pipeline.handle_line(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T12:00:00Z",
                "type": "participant_joined",
                "participant_id": "alice",
                "participant_name": "Алиса",
            },
        )
    )
    pipeline.handle_line(
        encode_pcm_frame(
            participant_id="alice",
            seq=0,
            sample_rate=16_000,
            pcm16_le=_tone(16_000),
        )
    )
    pipeline.finish()
    snap = pipeline.metrics_snapshot()
    assert int(snap["asr_errors"]) >= 1
    events = store.events_path.read_text(encoding="utf-8")
    assert "asr_error" in events


def test_ctrl_c_finish_writes_transcript_and_protocol(tmp_path: Path) -> None:
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    store = run_fixture_lines(
        build_demo_meeting_lines(chunk_seconds=0.25),
        meetings_root=tmp_path,
        meeting_id="ctrlc-1",
        asr=asr,
        window_seconds=0.5,
        async_asr=False,
    )
    assert store.transcript_md_path.is_file()
    assert store.transcript_md_path.stat().st_size > 0
    # Simulate post-Ctrl+C protocol write (live finally block).
    _write_protocol(
        store,
        provider="none",
        allow_cloud=False,
        base_url="",
        model="",
        prompts_dir=None,
    )
    assert store.protocol_md_path.is_file()
    assert store.protocol_md_path.stat().st_size > 0
    assert store.protocol_json_path.is_file()


def test_protocol_from_partial_transcript_after_crash(tmp_path: Path) -> None:
    """Crash mid-meeting still yields a protocol from whatever transcript exists."""
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    store = MeetingStore(tmp_path, "partial-proto")
    store.write_meta({"source": "live", "app_version": "0.1.21"})
    pipeline = MeetingPipeline(store, asr, window_seconds=0.5, async_asr=False)
    # Partial: joins + some PCM, no meeting_ended (bridge died).
    for line in build_demo_meeting_lines(chunk_seconds=0.25)[:-1]:
        pipeline.handle_line(line)
    pipeline.finish()
    assert store.read_transcript_lines()  # some lines exist
    _write_protocol(
        store,
        provider="none",
        allow_cloud=False,
        base_url="",
        model="",
        prompts_dir=None,
    )
    body = store.protocol_md_path.read_text(encoding="utf-8")
    assert body.strip()
    proto = json.loads(store.protocol_json_path.read_text(encoding="utf-8"))
    assert isinstance(proto, dict)


def test_gigaam_wav_write_raises_on_enospc(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Unit: GigaAM temp WAV write maps ENOSPC to OSError for asr_error path."""
    pytest.importorskip("gigaam")

    class _FakeModel:
        def transcribe(self, path: str) -> str:  # noqa: ARG002
            return "ok"

    eng = GigaAMEngine.__new__(GigaAMEngine)
    eng.model = "v2_ctc"
    eng._model = _FakeModel()

    real_open = __import__("wave").open

    def boom_open(*args, **kwargs):  # noqa: ANN001
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("wave.open", boom_open)
    with pytest.raises(OSError, match="gigaam wav write failed"):
        eng._transcribe_wav_bytes(_tone(1600), 16_000)
    monkeypatch.setattr("wave.open", real_open)
