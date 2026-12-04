from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.llm import ProtocolBuilder, default_config


def _load_case(case_dir: Path) -> tuple[list[str], list[dict]]:
    transcript = case_dir.joinpath("transcript.txt").read_text(encoding="utf-8").splitlines()
    participants = json.loads(case_dir.joinpath("participants.json").read_text(encoding="utf-8"))
    return transcript, participants


def test_extractive_golden_standup_has_decisions_actions_questions() -> None:
    case_dir = Path("testdata/protocol/golden/g01_standup")
    lines, participants = _load_case(case_dir)
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=lines,
        participants=participants,
    )
    assert protocol.summary
    assert protocol.decisions
    assert protocol.action_items
    assert protocol.open_questions


def test_extractive_golden_long_ru_has_non_empty_sections() -> None:
    case_dir = Path("testdata/protocol/golden/g03_long_ru")
    lines, participants = _load_case(case_dir)
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=lines,
        participants=participants,
    )
    assert protocol.topic
    assert protocol.summary
    assert protocol.key_discussions
