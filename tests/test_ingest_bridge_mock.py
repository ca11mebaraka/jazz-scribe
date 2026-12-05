from __future__ import annotations

import socket
import time
from pathlib import Path

import pytest

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.ingest_server import serve_ingest
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.transport import encode_message, encode_pcm_frame

pytestmark = pytest.mark.network

def test_tcp_ingest_from_bridge_frames(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "tcp1")
    pipeline = MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy")),
        window_seconds=0.5,
        names={"alice": "Алиса"},
    )
    server, _t = serve_ingest(pipeline.handle_line, host="127.0.0.1", port=0)
    host, port = server.server_address
    try:
        with socket.create_connection((host, port), timeout=2) as sock:
            sock.sendall(
                encode_message(
                    "event",
                    {
                        "ts": "t0",
                        "type": "participant_joined",
                        "participant_id": "alice",
                        "participant_name": "Алиса",
                    },
                )
            )
            pcm = b"\x00\x40" * 8000  # 0.5s @16k with energy
            sock.sendall(
                encode_pcm_frame(
                    participant_id="alice", seq=0, sample_rate=16000, pcm16_le=pcm
                )
            )
            sock.sendall(encode_message("event", {"ts": "t1", "type": "meeting_ended"}))
            time.sleep(0.3)
        pipeline.finish()
    finally:
        server.shutdown()

    assert store.participants_path.exists()
    assert store.events_path.read_text(encoding="utf-8").strip()
