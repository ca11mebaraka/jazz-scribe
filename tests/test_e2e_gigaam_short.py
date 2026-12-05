"""E2E short-fixture path with real GigaAM when extras are installed."""

from __future__ import annotations

import json
import wave
from pathlib import Path

import pytest

from jazz_scribe.asr.config import AsrConfig
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.transport import encode_pcm_frame

FIX_WAV = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "jazz_scribe"
    / "selftest"
    / "fixtures"
    / "audio"
    / "smoke_ru"
    / "s1.wav"
)


def _read_wav_pcm(path: Path) -> tuple[bytes, int]:
    with wave.open(str(path), "rb") as wf:
        assert wf.getsampwidth() == 2
        rate = wf.getframerate()
        pcm = wf.readframes(wf.getnframes())
    return pcm, rate


@pytest.mark.gigaam
def test_e2e_gigaam_short_fixture_artifacts(tmp_path: Path) -> None:
    pytest.importorskip("gigaam")
    pytest.importorskip("torch")
    if not FIX_WAV.is_file():
        pytest.skip(f"missing fixture {FIX_WAV}")

    from jazz_scribe.asr.factory import build_asr_engine
    from jazz_scribe.llm import ProtocolBuilder, default_config, render_protocol_md

    pcm, rate = _read_wav_pcm(FIX_WAV)
    # Keep short: at most ~3s to stay in CI/night budget when extras present.
    max_bytes = rate * 2 * 3
    pcm = pcm[:max_bytes]
    if len(pcm) < rate:  # <0.5s
        pytest.skip("fixture too short")

    store = MeetingStore(tmp_path, "e2e-gigaam")
    cfg = AsrConfig(engine="gigaam", profile="fast", language="ru", vad="energy")
    try:
        asr = build_asr_engine(cfg)
    except Exception as exc:  # noqa: BLE001 — model download/weight issues
        pytest.skip(f"gigaam engine unavailable: {exc}")

    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=2.0,
        names={"spk": "Спикер"},
        asr_profile="fast",
    )
    # Feed as one participant window
    step = rate * 2  # 1s chunks
    seq = 0
    for i in range(0, len(pcm), step):
        chunk = pcm[i : i + step]
        if len(chunk) < rate // 2:
            break
        pipe.handle_line(
            encode_pcm_frame(
                participant_id="spk",
                seq=seq,
                sample_rate=rate,
                pcm16_le=chunk,
            )
        )
        seq += 1
    pipe.finish()

    assert store.transcript_jsonl_path.is_file()
    assert store.meta_path.is_file()
    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert isinstance(meta, dict)

    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=store.read_transcript_lines(),
        participants=store.read_participants_raw(),
    )
    store.write_protocol(protocol.to_dict(), render_protocol_md(protocol))
    assert store.protocol_md_path.is_file()
    assert store.protocol_json_path.is_file()
    # Second protocol write is idempotent (still valid JSON/md)
    store.write_protocol(protocol.to_dict(), render_protocol_md(protocol))
    json.loads(store.protocol_json_path.read_text(encoding="utf-8"))
