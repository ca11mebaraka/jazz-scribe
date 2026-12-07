"""Wave 7: audio-path WER curve, secrets scrub, concurrent meetings, record-only WAV."""

from __future__ import annotations

import os
import struct
import threading
from pathlib import Path

import pytest

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr.pool import (
    acquire_shared_asr,
    pool_stats,
    release_shared_asr,
    reset_shared_asr_pool_for_tests,
)
from jazz_scribe.audio_io import (
    StreamingWavWriter,
    read_pcm16_wav,
    recover_wav_header,
    wav_duration_seconds,
)
from jazz_scribe.audio_path import (
    PREFERRED_ASR_RATE,
    DegradationSpec,
    apply_gain,
    curve_is_monotonic,
    degrade_pcm,
    detect_clipping,
    ensure_asr_rate,
    packet_loss_wer_curve,
    peak_normalize,
    resample_pcm16,
    tone_pcm,
)
from jazz_scribe.concurrent_meetings import (
    pick_free_port,
    run_concurrent_sessions,
    start_meeting_session,
)
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.secret_scrub import (
    sanitize_meeting_title,
    scan_artifacts_for_secrets,
    scrub_argv,
    scrub_exception,
    scrub_text,
)
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.transport import encode_pcm_frame
from jazz_scribe.vad import EnergyVad


def test_resample_48k_to_16k_preserves_energy_and_duration() -> None:
    src = tone_pcm(48_000, 0.5, freq=440.0, amp=0.3)
    dst = resample_pcm16(src, 48_000, 16_000)
    assert abs(len(dst) / 2 / 16_000 - 0.5) < 0.02
    from jazz_scribe.asr.postprocess import pcm_rms

    # Anti-aliased path must not collapse to silence (naive drop risk).
    assert pcm_rms(dst) > 0.05


def test_ensure_asr_rate_noop_at_16k() -> None:
    pcm = tone_pcm(16_000, 0.2)
    out, rate = ensure_asr_rate(pcm, 16_000)
    assert rate == PREFERRED_ASR_RATE
    assert out == pcm


def test_peak_normalize_and_soft_clip_reduce_hard_clipping() -> None:
    hot = apply_gain(tone_pcm(16_000, 0.3, amp=0.9), 4.0, soft_clip=False)
    soft = apply_gain(tone_pcm(16_000, 0.3, amp=0.9), 4.0, soft_clip=True)
    assert detect_clipping(hot) > detect_clipping(soft)
    quiet = tone_pcm(16_000, 0.3, amp=0.05)
    boosted = peak_normalize(quiet, target_peak=0.35, min_peak=0.01)
    from jazz_scribe.asr.postprocess import pcm_rms

    assert pcm_rms(boosted) > pcm_rms(quiet)


def test_packet_loss_wer_curve_monotonic_sova_like() -> None:
    points = packet_loss_wer_curve(losses=(0.0, 0.02, 0.05, 0.10), seed=11)
    assert [p.packet_loss for p in points] == [0.0, 0.02, 0.05, 0.10]
    assert points[0].wer < 0.15
    assert points[-1].wer > points[0].wer
    assert curve_is_monotonic(points)
    # Live-path degrade must end at 16 kHz.
    pcm = tone_pcm(48_000, 0.4)
    out, rate = degrade_pcm(
        pcm,
        48_000,
        DegradationSpec(packet_loss=0.05, opus_artifacts=True, resample_from=48_000),
    )
    assert rate == 16_000
    assert len(out) > 0


def test_vad_threshold_keeps_quiet_normalized_speech() -> None:
    vad = EnergyVad()
    quiet = tone_pcm(16_000, 0.4, amp=0.03)
    prepared = peak_normalize(quiet, min_peak=0.01)
    assert vad.is_speech(prepared, 16_000)


def test_gated_engine_resamples_before_mock() -> None:
    asr = build_asr_engine(AsrConfig(engine="mock"))
    pcm48 = tone_pcm(48_000, 0.5, amp=0.2)
    text = asr.transcribe(
        AudioSegment("alice", 0, 1, 48_000, pcm48),
    )
    assert text  # not silenced by wrong-rate VAD


def test_secret_scrub_text_argv_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JAZZ_SDK_KEY", "super-secret-sdk-key-value")
    monkeypatch.setenv("JAZZ_ROOM_PASSWORD", "RoomPass99")
    assert "super-secret" not in scrub_text("key=super-secret-sdk-key-value leak")
    assert "RoomPass99" not in scrub_text("password=RoomPass99")
    argv = scrub_argv(
        ["node", "bridge", "--password", "RoomPass99", "--token=abc123xyz"]
    )
    assert "***" in argv
    assert "RoomPass99" not in " ".join(argv)
    assert "RoomPass99" not in scrub_exception(RuntimeError("password=RoomPass99 boom"))


def test_artifact_scanner_finds_and_misses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("JAZZ_SDK_KEY", "scan-canary-key-123456")
    dirty = tmp_path / "run"
    dirty.mkdir()
    (dirty / "bridge.log").write_text(
        "boot ok JAZZ_SDK_KEY=scan-canary-key-123456\n", encoding="utf-8"
    )
    (dirty / "ok.json").write_text('{"JAZZ_SDK_KEY_present": true}\n', encoding="utf-8")
    hits = scan_artifacts_for_secrets(dirty)
    assert "bridge.log" in hits
    assert "ok.json" not in hits


def test_sanitize_meeting_title_and_meetings_perms(tmp_path: Path) -> None:
    assert ".." not in sanitize_meeting_title("../evil/../x")
    assert "/" not in sanitize_meeting_title("a/b\\c")
    store = MeetingStore(tmp_path / "meetings", 'meet:<>|"bad"')
    assert store.path.is_dir()
    if os.name != "nt":
        mode = store.path.stat().st_mode & 0o777
        assert mode == 0o700
        root_mode = (tmp_path / "meetings").stat().st_mode & 0o777
        assert root_mode == 0o700


def test_concurrent_meetings_isolation_and_ports(tmp_path: Path) -> None:
    reset_shared_asr_pool_for_tests()
    a = start_meeting_session(tmp_path, "wave7-a", asr_config=AsrConfig(engine="mock"))
    b = start_meeting_session(tmp_path, "wave7-b", asr_config=AsrConfig(engine="mock"))
    assert a.store.path != b.store.path
    assert a.port != b.port
    assert pick_free_port() > 0

    def worker(session: object) -> None:
        from jazz_scribe.concurrent_meetings import MeetingSession

        assert isinstance(session, MeetingSession)
        pcm = tone_pcm(16_000, 0.3)
        line = encode_pcm_frame(
            participant_id="alice",
            seq=1,
            sample_rate=16_000,
            pcm16_le=pcm,
        )
        session.pipeline.handle_line(line)
        session.pipeline.finish()

    errors = run_concurrent_sessions([a, b], worker)
    assert errors == [None, None]
    assert (a.store.path / "events.jsonl").is_file()
    assert (b.store.path / "events.jsonl").is_file()


def test_shared_asr_pool_refcount(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_shared_asr_pool_for_tests()
    sentinel: object = object()
    calls = {"n": 0}

    def _fake_build(cfg: AsrConfig) -> object:
        calls["n"] += 1
        return sentinel

    monkeypatch.setattr("jazz_scribe.asr.pool.build_asr_engine", _fake_build)
    cfg = AsrConfig(engine="gigaam", profile="fast")
    e1 = acquire_shared_asr(cfg)
    e2 = acquire_shared_asr(cfg)
    assert e1 is e2 is sentinel
    assert calls["n"] == 1
    assert pool_stats()["engines"] == 1
    release_shared_asr(e1, cfg)  # type: ignore[arg-type]
    release_shared_asr(e2, cfg)  # type: ignore[arg-type]
    assert pool_stats()["engines"] == 0


def test_concurrent_crash_cleanup(tmp_path: Path) -> None:
    session = start_meeting_session(
        tmp_path, "wave7-crash", asr_config=AsrConfig(engine="none")
    )
    pcm = tone_pcm(16_000, 0.25)
    session.pipeline.handle_line(
        encode_pcm_frame(
            participant_id="bob",
            seq=0,
            sample_rate=16_000,
            pcm16_le=pcm,
        )
    )
    # Simulate abrupt abort before finish().
    session.crash_cleanup()
    rec = session.store.path / "recordings" / "bob.wav"
    # May or may not exist depending on segment flush; cleanup must not raise.
    if rec.is_file():
        recover_wav_header(rec)


def test_record_only_mode_buffers_without_transcript(tmp_path: Path) -> None:
    asr = build_asr_engine(AsrConfig(engine="none"))
    store = MeetingStore(tmp_path, "record-only")
    pipe = MeetingPipeline(store, asr, window_seconds=0.2, async_asr=False)
    assert pipe.asr_mode == "record"
    pcm = tone_pcm(16_000, 0.5)
    for seq in range(4):
        pipe.handle_line(
            encode_pcm_frame(
                participant_id="alice",
                seq=seq,
                sample_rate=16_000,
                pcm16_le=pcm,
            )
        )
    pipe.finish()
    assert not store.transcript_jsonl_path.is_file() or (
        store.transcript_jsonl_path.read_text(encoding="utf-8").strip() == ""
    )
    deferred = list((store.path / "deferred_pcm").glob("*.wav"))
    assert deferred
    pcm_out, rate = read_pcm16_wav(deferred[0])
    assert rate == 16_000
    assert len(pcm_out) > 0
    rec = store.path / "recordings" / "alice.wav"
    assert rec.is_file()
    assert wav_duration_seconds(rec) > 0.1


def test_streaming_wav_header_recover_after_sigkill(tmp_path: Path) -> None:
    path = tmp_path / "killed.wav"
    writer = StreamingWavWriter(path, 16_000)
    chunk = tone_pcm(16_000, 0.4)
    writer.write_pcm(chunk)
    # SIGKILL: leave file handle without close(); corrupt sizes to zero.
    writer._fh.flush()  # noqa: SLF001 — intentional crash simulation
    raw = path.read_bytes()
    # Zero out data size fields (RIFF size @4, data size @40).
    broken = bytearray(raw)
    struct.pack_into("<I", broken, 4, 0)
    struct.pack_into("<I", broken, 40, 0)
    path.write_bytes(broken)
    assert recover_wav_header(path) == path
    pcm, rate = read_pcm16_wav(path)
    assert rate == 16_000
    assert abs(len(pcm) / 2 / rate - 0.4) < 0.05


def test_streaming_wav_writer_resumes_without_wiping(tmp_path: Path) -> None:
    """Process restart must append to recordings/<pid>.wav, not truncate."""
    path = tmp_path / "p0.wav"
    first = StreamingWavWriter(path, 16_000)
    first.write_pcm(tone_pcm(16_000, 0.5))
    first.close()
    before = path.stat().st_size
    pcm_before, rate_before = read_pcm16_wav(path)
    assert rate_before == 16_000
    assert abs(len(pcm_before) / 2 / rate_before - 0.5) < 0.05

    second = StreamingWavWriter(path, 16_000)
    second.write_pcm(tone_pcm(16_000, 0.25))
    second.close()
    assert path.stat().st_size > before
    pcm, rate = read_pcm16_wav(path)
    assert rate == 16_000
    assert abs(len(pcm) / 2 / rate - 0.75) < 0.08


def test_reopen_at_a_new_rate_keeps_the_previous_wav(tmp_path: Path) -> None:
    """A device that changes rate must not truncate the recording already on disk."""
    path = tmp_path / "анна.wav"
    first = StreamingWavWriter(path, 16_000)
    first.write_pcm(tone_pcm(16_000, 0.5, amp=0.2))
    first.close()

    second = StreamingWavWriter(path, 48_000)
    second.write_pcm(tone_pcm(48_000, 0.2, amp=0.2))
    second.close()

    pcm, rate = read_pcm16_wav(path)
    assert rate == 16_000
    assert abs(len(pcm) / 2 / rate - 0.5) < 0.05
    sibling = tmp_path / "анна-48000.wav"
    assert second.path == sibling
    pcm2, rate2 = read_pcm16_wav(sibling)
    assert rate2 == 48_000
    assert abs(len(pcm2) / 2 / rate2 - 0.2) < 0.05


def test_race_two_pipelines_same_root(tmp_path: Path) -> None:
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def run(mid: str) -> None:
        try:
            store = MeetingStore(tmp_path, mid)
            pipe = MeetingPipeline(
                store, build_asr_engine(AsrConfig(engine="mock")), window_seconds=0.25
            )
            barrier.wait(timeout=5)
            for seq in range(6):
                pipe.handle_line(
                    encode_pcm_frame(
                        participant_id="p",
                        seq=seq,
                        sample_rate=16_000,
                        pcm16_le=tone_pcm(16_000, 0.15),
                    )
                )
            pipe.finish()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    t1 = threading.Thread(target=run, args=("race-a",))
    t2 = threading.Thread(target=run, args=("race-b",))
    t1.start()
    t2.start()
    t1.join(timeout=30)
    t2.join(timeout=30)
    assert errors == []
    assert (tmp_path / "race-a").is_dir()
    assert (tmp_path / "race-b").is_dir()
