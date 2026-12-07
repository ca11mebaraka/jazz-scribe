"""Two speakers interrupt, chat floods, reports export, updater sees 0.1.23."""

from __future__ import annotations

import re
from pathlib import Path

from jazz_scribe import __version__
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.asr.polish import PolishOptions
from jazz_scribe.audio_path import tone_pcm
from jazz_scribe.chat_sanitize import DEFAULT_TEXT_MAX
from jazz_scribe.llm import (
    ProtocolBuilder,
    default_config,
    render_protocol_html,
    render_protocol_json,
    render_protocol_md,
)
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.scribe_commands import ChatCommandsConfig
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.transport import encode_chat_message_event, encode_message, encode_pcm_frame
from tests.test_update_jazz_scribe import PS1, compare_semver


class _SpyAsr:
    name = "mock"
    model = "fixture-v1"
    cpu_threads = 1

    def __init__(self) -> None:
        self.inner = MockAsrEngine(
            phrases={
                "анна": ["решили перенести релиз на пятницу"],
                "борис": ["Борис перебивает, вернёмся к Анне"],
            }
        )
        self.seen: list[AudioSegment] = []

    def set_profile(self, profile: str) -> None:
        self.inner.set_profile(profile)

    def transcribe(self, segment: AudioSegment) -> str:
        self.seen.append(segment)
        return self.inner.transcribe(segment)


def _frame(pid: str, seq: int, pcm: bytes) -> bytes:
    return encode_pcm_frame(
        participant_id=pid,
        seq=seq,
        sample_rate=16_000,
        pcm16_le=pcm,
    )


def test_interruption_keeps_speakers_apart_then_exports(
    tmp_path: Path,
) -> None:
    root = tmp_path / "Документы Jazz"
    store = MeetingStore(root, "встреча утро")
    spy = _SpyAsr()
    pipe = MeetingPipeline(
        store,
        spy,
        window_seconds=0.5,
        async_asr=False,
        polish=PolishOptions(enabled=False),
        chat_commands=ChatCommandsConfig(allow="any"),
        chat_source="mock",
    )
    ts = "2026-12-07T07:10:00Z"
    pipe.handle_line(
        encode_message(
            "event",
            {"ts": ts, "type": "meeting_started", "detail": {"mode": "mock"}},
        )
    )
    for pid, name in (("анна", "Анна"), ("борис", "Борис")):
        pipe.handle_line(
            encode_message(
                "event",
                {
                    "ts": ts,
                    "type": "participant_joined",
                    "participant_id": pid,
                    "participant_name": name,
                },
            )
        )

    anna_open = tone_pcm(16_000, 0.3, amp=0.25)
    boris = tone_pcm(16_000, 0.5, amp=0.2)
    anna_rest = tone_pcm(16_000, 0.2, amp=0.25)
    pipe.handle_line(_frame("анна", 0, anna_open))
    pipe.handle_line(_frame("борис", 1, boris))
    pipe.handle_line(_frame("анна", 2, anna_rest))
    assert len(spy.seen) == 2
    assert spy.seen[0].participant_id == "борис"
    assert spy.seen[0].pcm16_le == boris
    assert spy.seen[1].participant_id == "анна"
    assert spy.seen[1].pcm16_le == anna_open + anna_rest
    assert boris not in spy.seen[1].pcm16_le

    texts_before_chat = [row["text"] for row in store.read_transcript_segments()]
    assert texts_before_chat == [
        "Борис перебивает, вернёмся к Анне",
        "решили перенести релиз на пятницу",
    ]
    lines = store.transcript_md_path.read_text(encoding="utf-8").splitlines()
    assert lines[0].endswith("Борис: Борис перебивает, вернёмся к Анне")
    assert lines[1].endswith("Анна: решили перенести релиз на пятницу")

    for i in range(40):
        pipe.handle_line(
            encode_chat_message_event(
                message_id=f"flood-{i}",
                text=f"реплика чата {i}",
                created_at=ts,
                participant_id="анна" if i % 2 == 0 else "борис",
                participant_name="Анна" if i % 2 == 0 else "Борис",
                source="mock",
            )
        )
    pipe.handle_line(
        encode_chat_message_event(
            message_id="flood-tail",
            text=("я" * DEFAULT_TEXT_MAX) + "ХВОСТ",
            created_at=ts,
            participant_id="борис",
            participant_name="Борис",
            source="mock",
        )
    )
    pipe.finish()
    chat = store.chat_md_path.read_text(encoding="utf-8")
    for i in range(40):
        assert f"реплика чата {i}" in chat
    assert "ХВОСТ" not in chat
    assert "…" in chat
    assert [row["text"] for row in store.read_transcript_segments()] == texts_before_chat

    builder = ProtocolBuilder(default_config(provider="none"))
    protocol = builder.build(
        transcript_lines=store.read_transcript_lines(),
        participants=store.read_participants_raw(),
    )
    export = root / "отчёты встречи"
    export.mkdir()
    md = render_protocol_md(protocol)
    html = render_protocol_html(protocol)
    js = render_protocol_json(protocol)
    (export / "protocol.md").write_text(md, encoding="utf-8")
    (export / "protocol.html").write_text(html, encoding="utf-8")
    (export / "protocol.json").write_text(js, encoding="utf-8")
    blob = md + html + js
    assert "Анна" in blob and "Борис" in blob
    assert "перенести релиз на пятницу" in blob
    assert "<h1>" in html and "Протокол" in html
    assert '"participants"' in js


def test_updater_sees_0_1_23_candidate_without_tagging() -> None:
    # The scenario is about semver ordering, not about the exact shipped version.
    assert __version__.startswith("0.1.")
    assert compare_semver("0.1.22", "0.1.23") < 0
    assert compare_semver("0.1.23-rc.1", "0.1.22") > 0
    assert compare_semver("0.1.23-rc.1", "0.1.23") < 0
    text = PS1.read_text(encoding="utf-8")
    assert "if ($rel.prerelease -and -not $AllowPrerelease)" in text
    match = re.search(r"AssetRegex\s*=\s*'([^']+)'", text)
    assert match is not None
    pattern = re.sub(r"\(\?<ver>", "(?P<ver>", match.group(1))
    rx = re.compile(pattern)
    stable = rx.match("jazz-scribe-0.1.23-win-x64.zip")
    candidate = rx.match("jazz-scribe-0.1.23-rc.1-win-x64.zip")
    assert stable is not None and stable.group("ver") == "0.1.23"
    assert candidate is not None and candidate.group("ver") == "0.1.23-rc.1"
