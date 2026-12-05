"""Wave 4: network flap, load, /scribe rate-limit/injection, alerts, SIGTERM path."""

from __future__ import annotations

import json
import math
import struct
import threading
from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr.postprocess import clean_asr_text, pcm_rms
from jazz_scribe.chat_sanitize import sanitize_chat_text, sanitize_display_name
from jazz_scribe.chat_store import chat_record_from_event_detail
from jazz_scribe.cli import _write_protocol, main
from jazz_scribe.live_alerts import AlertThresholds, evaluate_alerts
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.scribe_commands import (
    REPLY_RATE_LIMITED,
    ChatCommandsConfig,
    ScribeCommandHandler,
)
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.simulator import (
    _noise_pcm,
    _silence_pcm,
    build_resilience_load_lines,
    run_resilience_load,
)
from jazz_scribe.transport import encode_chat_message_event, encode_message, encode_pcm_frame
from jazz_scribe.vad import EnergyVad


def test_sanitize_strips_injection_and_controls() -> None:
    name = sanitize_display_name("Николай\x00 <script>alert(1)</script>")
    assert "\x00" not in name
    assert "<script" not in name.casefold()
    assert "Николай" in name or "иколай" in name.casefold() or name == "Участник"
    text = sanitize_chat_text("ок {{system}} javascript:alert(1) нормальный текст")
    assert "javascript:" not in text.casefold()
    assert "‹filtered›" in text
    assert "нормальный" in text


def test_chat_record_sanitizes_name_and_text() -> None:
    rec = chat_record_from_event_detail(
        ts="2026-12-06T12:00:00Z",
        participant_id="p1",
        participant_name="Bob\x00<script>",
        detail={
            "message_id": "m1",
            "text": "hi <script>x</script> /scribe pause",
            "source": "sdk",
        },
        event_type="chat_message",
    )
    assert rec is not None
    assert "\x00" not in (rec.participant_name or "")
    assert "<script" not in (rec.text or "").casefold()


def test_scribe_rate_limit_blocks_spam() -> None:
    handler = ScribeCommandHandler(
        ChatCommandsConfig(allow="any", rate_limit_per_minute=3)
    )
    now = 1000.0
    for i in range(3):
        d = handler.handle(
            "/scribe status",
            participant_id="op1",
            participant_name="Оператор",
            now=now + i * 0.1,
        )
        assert d is not None and d.accepted
    blocked = handler.handle(
        "/scribe status",
        participant_id="op1",
        participant_name="Оператор",
        now=now + 1.0,
    )
    assert blocked is not None
    assert blocked.accepted is False
    assert blocked.reason == "rate_limited"
    assert blocked.reply_text == REPLY_RATE_LIMITED


def test_scribe_parallel_commands_threadsafe() -> None:
    handler = ScribeCommandHandler(
        ChatCommandsConfig(allow="any", rate_limit_per_minute=100)
    )
    results: list[str | None] = []

    def _worker(pid: str) -> None:
        d = handler.handle(
            "/scribe status",
            participant_id=pid,
            participant_name=f"U-{pid}",
        )
        results.append(None if d is None else d.effect)

    threads = [threading.Thread(target=_worker, args=(f"p{i}",)) for i in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("status") == 16


def test_scribe_unknown_and_non_ascii_long() -> None:
    handler = ScribeCommandHandler(ChatCommandsConfig(allow="any"))
    unk = handler.handle(
        "/scribe взлом --all",
        participant_id="p1",
        participant_name="Иван",
    )
    assert unk is not None and unk.reason == "unknown_command"
    long_msg = "/scribe status " + ("я" * 5000)
    # Not a valid status (has args) → unknown
    d = handler.handle(long_msg.strip(), participant_id="p1", participant_name="Иван")
    assert d is not None
    assert d.accepted is False


def test_resilience_load_30_speakers_rejoin_no_dup_rows(tmp_path: Path) -> None:
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    metrics = run_resilience_load(
        meetings_root=tmp_path,
        meeting_id="resil-32",
        asr=asr,
        speakers=32,
        async_asr=False,
        silence_minutes=0.5,
    )
    assert metrics["speakers"] == 32
    assert int(metrics["participant_rows"] or 0) == 32
    assert int(metrics["rejoin_total"] or 0) >= 1
    assert metrics["asr_errors"] == 0
    meta = json.loads((tmp_path / "resil-32" / "run_meta.json").read_text(encoding="utf-8"))
    assert meta["source"] == "resilience-load"


def test_network_flap_transcript_no_duplicate_consecutive(tmp_path: Path) -> None:
    from jazz_scribe.asr.mock import MockAsrEngine

    # Fixed phrase so reconnect double-fire produces identical consecutive lines.
    asr = MockAsrEngine(phrases={"alice": ["одна и та же фраза"], "*": ["одна и та же фраза"]})
    store = MeetingStore(tmp_path, "flap-1")
    pipeline = MeetingPipeline(
        store,
        asr,
        window_seconds=0.5,
        async_asr=False,
        names={"alice": "Алиса"},
    )
    pipeline.handle_line(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T10:00:00Z",
                "type": "participant_joined",
                "participant_id": "alice",
                "participant_name": "Алиса",
            },
        )
    )
    # Two identical segments in a row (reconnect double-fire) → one transcript line.
    pcm = struct.pack("<h", 1000) * 8000
    for seq in (0, 1):
        pipeline.handle_line(
            encode_pcm_frame(
                participant_id="alice", seq=seq, sample_rate=16_000, pcm16_le=pcm
            )
        )
    pipeline.handle_line(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T10:01:00Z",
                "type": "bridge_reconnected",
                "detail": {"attempt": 2, "resumed": True},
            },
        )
    )
    pipeline.handle_line(
        encode_pcm_frame(
            participant_id="alice", seq=2, sample_rate=16_000, pcm16_le=pcm
        )
    )
    pipeline.finish()
    lines = [ln for ln in store.read_transcript_lines() if ln.strip()]
    # Mock returns same phrase for same speaker — consecutive dedupe keeps count low.
    assert len(lines) >= 1
    assert len(lines) <= 2


def test_vad_and_hallucination_on_silence_and_noise() -> None:
    vad = EnergyVad(min_speech_ms=50)
    silence = _silence_pcm(16_000, 1.0)
    assert vad.is_speech(silence, 16_000) is False
    noise = _noise_pcm(16_000, 1.0, amplitude=0.25)
    # Noise may or may not pass energy VAD; hallucination filter must clear music dumps.
    assert clean_asr_text("[музыка]", profile="balanced", segment_duration_s=1.0) == ""
    assert (
        clean_asr_text(
            "Продолжение следует",
            profile="balanced",
            segment_duration_s=1.0,
            pcm_rms_value=pcm_rms(noise),
        )
        == ""
    )
    assert (
        clean_asr_text(
            "Thanks for watching",
            profile="balanced",
            segment_duration_s=1.0,
            pcm_rms_value=0.01,
        )
        == ""
    )
    # Loud speech-like tone should still be considered speech by VAD.
    loud = struct.pack(
        "<" + "h" * 8000,
        *[int(0.5 * 32767 * math.sin(2 * math.pi * 440 * i / 16000)) for i in range(8000)],
    )
    assert vad.is_speech(loud, 16_000) is True


def test_alert_thresholds_fire() -> None:
    alerts = evaluate_alerts(
        {
            "max_queue_lag_seconds": 12.0,
            "overflow_drop_count": 3,
            "lost_audio_seconds": 8.0,
            "rss_mb": 500.0,
        },
        thresholds=AlertThresholds(
            lag_seconds=8.0,
            overflow_drops=1,
            lost_audio_seconds=5.0,
            rss_mb=400.0,
            rss_growth_mb=100.0,
        ),
        rss_before_mb=100.0,
    )
    codes = {a.code for a in alerts}
    assert "asr_queue_lag" in codes
    assert "asr_queue_overflow" in codes
    assert "audio_loss" in codes
    assert "rss_high" in codes
    assert "rss_growth" in codes


def test_sigterm_finish_writes_protocol(tmp_path: Path) -> None:
    """Simulate mid-ASR stop: finish + protocol from partial transcript."""
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    store = MeetingStore(tmp_path, "sigterm-1")
    pipeline = MeetingPipeline(store, asr, window_seconds=0.5, async_asr=False)
    for line in build_resilience_load_lines(speakers=4, rapid_churn=2)[:-1]:
        pipeline.handle_line(line)
    # Crash/SIGTERM path: finish without meeting_ended.
    pipeline.finish()
    assert store.transcript_md_path.is_file()
    _write_protocol(
        store,
        provider="none",
        allow_cloud=False,
        base_url="",
        model="",
        prompts_dir=None,
    )
    assert store.protocol_md_path.stat().st_size > 0
    # Resume same folder appends.
    pipeline2 = MeetingPipeline(store, asr, window_seconds=0.5, async_asr=False)
    pipeline2.handle_line(
        encode_chat_message_event(
            message_id="after-resume",
            text="/scribe status",
            created_at="2026-12-06T16:00:00Z",
            participant_id="p0",
            participant_name="Участник-1",
            source="mock",
        )
    )
    pipeline2.finish()
    chat = store.chat_jsonl_path.read_text(encoding="utf-8")
    assert "after-resume" in chat


def test_resilience_load_cli(tmp_path: Path) -> None:
    assert (
        main(
            [
                "resilience-load",
                "--meetings-root",
                str(tmp_path),
                "--meeting-id",
                "cli-resil",
                "--speakers",
                "30",
                "--asr",
                "mock",
                "--sync-asr",
            ]
        )
        == 0
    )
    assert (tmp_path / "cli-resil" / "run_meta.json").exists()


def test_gated_asr_empty_on_silence_segment() -> None:
    from jazz_scribe.asr.factory import GatedAsrEngine
    from jazz_scribe.asr.mock import MockAsrEngine

    eng = GatedAsrEngine(MockAsrEngine(phrases={"*": ["галлюцинация"]}), EnergyVad())
    silence = AudioSegment("p0", 0, 0, 16_000, _silence_pcm(16_000, 1.0))
    assert eng.transcribe(silence) == ""
