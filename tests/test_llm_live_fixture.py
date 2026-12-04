from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.llm import ProtocolBuilder, default_config


def test_live_asr_fixture_extractive_protocol_not_empty() -> None:
    case_dir = Path("docs/verification/live-asr-whisper-2026-12-05/live-asr-whisper-1")
    transcript = case_dir.joinpath("transcript.md").read_text(encoding="utf-8").splitlines()
    participants = json.loads(case_dir.joinpath("participants.json").read_text(encoding="utf-8"))
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=transcript,
        participants=participants,
    )
    assert protocol.topic
    assert protocol.summary
    assert protocol.participants
    assert protocol.meta.get("mode") == "extractive"
