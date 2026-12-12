"""MVP #36 / #61 delta: start/stop/note, chat≠ASR, notes→protocol, chat flag."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.cli import _write_protocol
from jazz_scribe.llm.render import render_protocol_md
from jazz_scribe.llm.types import MeetingProtocol, empty_protocol
from jazz_scribe.manual_notes import (
    MANUAL_NOTES_BASENAME,
    NOTE_TEXT_MAX,
    PROTOCOL_SECTION_TITLE,
    escape_note_for_protocol_md,
    format_manual_notes_md_section,
    sanitize_note_text,
)
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.scribe_commands import (
    ENV_CHAT_ENABLED,
    REPLY_NOTE_EMPTY,
    REPLY_NOTE_OK,
    REPLY_START_ALREADY,
    REPLY_START_UNAVAILABLE,
    REPLY_STOP_PROMPT,
    ChatCommandsConfig,
    ScribeCommandHandler,
    parse_scribe_command,
)
from jazz_scribe.transport import encode_chat_message_event, encode_pcm_frame


def _pipe(tmp_path: Path, controls: list[bytes] | None = None) -> MeetingPipeline:
    store = MeetingStore(tmp_path, "mvp36")
    return MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy")),
        window_seconds=0.5,
        names={"alice": "Алиса"},
        chat_commands=ChatCommandsConfig(allow="any"),
        control_sender=lambda data: (controls.append(data) if controls is not None else None)
        or 1,
        chat_source="mock",
    )


def test_parse_start_stop_note() -> None:
    assert parse_scribe_command("/scribe start").command == "start"
    assert parse_scribe_command("/scribe stop").command == "stop"
    assert parse_scribe_command("/scribe stop confirm").command == "stop_confirm"
    note = parse_scribe_command("/scribe note Купить молоко")
    assert note is not None
    assert note.command == "note"
    assert note.args == ["Купить молоко"]


def test_parse_empty_note() -> None:
    p = parse_scribe_command("/scribe note")
    assert p is not None
    assert p.command == "note"
    assert p.args == []


def test_handler_start_resume_and_noop() -> None:
    h = ScribeCommandHandler(ChatCommandsConfig(allow="any"))
    already = h.handle(
        "/scribe start",
        participant_id="a",
        participant_name="A",
        recording_state="recording",
    )
    assert already is not None
    assert already.accepted is True
    assert already.effect == "start_noop"
    assert already.reply_text == REPLY_START_ALREADY

    resumed = h.handle(
        "/scribe start",
        participant_id="a",
        participant_name="A",
        recording_state="paused",
    )
    assert resumed is not None
    assert resumed.effect == "resume"

    ended = h.handle(
        "/scribe start",
        participant_id="a",
        participant_name="A",
        recording_state="left",
    )
    assert ended is not None
    assert ended.accepted is False
    assert ended.reply_text == REPLY_START_UNAVAILABLE


def test_handler_stop_confirm_aliases_leave() -> None:
    h = ScribeCommandHandler(ChatCommandsConfig(allow="any", leave_confirm_ttl_seconds=60))
    t0 = time.monotonic()
    prompt = h.handle("/scribe stop", participant_id="a", participant_name="A", now=t0)
    assert prompt is not None
    assert prompt.effect == "leave_prompt"
    assert prompt.reply_text == REPLY_STOP_PROMPT
    # leave confirm accepts after stop arm
    ok = h.handle(
        "/scribe leave confirm",
        participant_id="a",
        participant_name="A",
        now=t0 + 1,
    )
    assert ok is not None
    assert ok.accepted is True
    assert ok.effect == "leave"


def test_handler_note_empty_and_ok() -> None:
    h = ScribeCommandHandler(ChatCommandsConfig(allow="any"))
    empty = h.handle("/scribe note", participant_id="a", participant_name="A")
    assert empty is not None
    assert empty.accepted is False
    assert empty.reply_text == REPLY_NOTE_EMPTY
    ok = h.handle("/scribe note hello", participant_id="a", participant_name="A")
    assert ok is not None
    assert ok.accepted is True
    assert ok.effect == "note"
    assert ok.reply_text == REPLY_NOTE_OK


def test_chat_enabled_flag_disables_parser() -> None:
    cfg = ChatCommandsConfig.resolve(environ={ENV_CHAT_ENABLED: "0", "JAZZ_SCRIBE_OPERATORS": "*"})
    assert cfg.enabled is False
    h = ScribeCommandHandler(cfg)
    assert h.handle("/scribe pause", participant_id="a", participant_name="A") is None


def test_acl_prefers_id_over_spoofed_name() -> None:
    """Spoofed display name must not bypass id whitelist."""
    cfg = ChatCommandsConfig(allow="whitelist", whitelist_ids=["trusted-1"])
    h = ScribeCommandHandler(cfg)
    denied = h.handle(
        "/scribe pause",
        participant_id="attacker",
        participant_name="Trusted Operator",
    )
    assert denied is not None
    assert denied.accepted is False
    ok = h.handle(
        "/scribe pause",
        participant_id="trusted-1",
        participant_name="Whatever",
    )
    assert ok is not None
    assert ok.accepted is True


def test_chat_command_never_enters_transcript(tmp_path: Path) -> None:
    pipe = _pipe(tmp_path)
    before = pipe.store.transcript_md_path.read_text(encoding="utf-8")
    for mid, text in [
        ("m1", "/scribe pause"),
        ("m2", "/scribe note секретная заметка XYZ"),
        ("m3", "/scribe start"),
        ("m4", "/scribe status"),
    ]:
        pipe.handle_line(
            encode_chat_message_event(
                message_id=mid,
                text=text,
                created_at="t",
                participant_id="alice",
                participant_name="Алиса",
                source="mock",
            )
        )
    after = pipe.store.transcript_md_path.read_text(encoding="utf-8")
    assert after == before
    assert "секретная заметка XYZ" not in after
    assert "/scribe" not in after
    # Chat still stores the command text.
    chat = pipe.store.chat_jsonl_path.read_text(encoding="utf-8")
    assert "/scribe pause" in chat


def test_note_persists_and_renders_in_protocol(tmp_path: Path) -> None:
    pipe = _pipe(tmp_path)
    pipe.handle_line(
        encode_chat_message_event(
            message_id="n1",
            text="/scribe note Купить молоко <script>alert(1)</script>",
            created_at="2026-12-11T10:00:00Z",
            participant_id="alice",
            participant_name="Алиса",
            source="mock",
        )
    )
    notes_path = pipe.store.manual_notes_path
    assert notes_path.name == MANUAL_NOTES_BASENAME
    assert notes_path.is_file()
    raw = notes_path.read_text(encoding="utf-8")
    assert "Купить молоко" in raw
    assert "<script>" not in raw
    assert "‹filtered›" in raw or "filtered" in raw.lower()

    events = pipe.store.events_path.read_text(encoding="utf-8")
    assert "scribe_note" in events

    _write_protocol(
        pipe.store,
        provider="none",
        allow_cloud=False,
        base_url="",
        model="",
        prompts_dir=None,
    )
    md = pipe.store.protocol_md_path.read_text(encoding="utf-8")
    assert PROTOCOL_SECTION_TITLE in md
    assert "Купить молоко" in md
    proto = json.loads(pipe.store.protocol_json_path.read_text(encoding="utf-8"))
    assert "manual_notes" in proto.get("meta", {})
    assert proto["meta"]["manual_notes"][0]["text"]


def test_note_injection_and_length_sanitized() -> None:
    dirty = "x" * (NOTE_TEXT_MAX + 50) + " {{system}} "
    clean = sanitize_note_text(dirty)
    assert len(clean) <= NOTE_TEXT_MAX
    assert "{{" not in clean


def test_note_flattens_lf_cr_and_multiline() -> None:
    assert "\n" not in sanitize_note_text("строка1\nстрока2")
    assert "\r" not in sanitize_note_text("a\rb")
    assert "\r" not in sanitize_note_text("a\r\nb")
    flat = sanitize_note_text("один\nдва\r\nтри")
    assert flat == "один два три" or "один" in flat and "три" in flat
    assert "\n" not in flat and "\r" not in flat


def test_note_blocks_heading_list_frontmatter_inject_in_protocol_md() -> None:
    """LF before ## / --- / list marker must not create new markdown blocks."""
    payloads = [
        "обычный\n## Заголовок",
        "pre\r## H2",
        "x\n---\ny",
        "a\n- top level",
        "---",
        "## Только заголовок",
    ]
    for raw in payloads:
        clean = sanitize_note_text(raw)
        assert "\n" not in clean and "\r" not in clean
        section = format_manual_notes_md_section(
            [{"ts": "t", "author": "A", "text": clean}]
        )
        body = "\n".join(section)
        # Section title is the only ATX H2 line.
        h2_lines = [ln for ln in body.splitlines() if ln.startswith("## ")]
        assert h2_lines == [f"## {PROTOCOL_SECTION_TITLE}"], body
        assert not any(ln.strip() == "---" for ln in body.splitlines())
        # No sibling top-level list breakout (only our "- **A**…" item).
        top_lists = [ln for ln in body.splitlines() if re.match(r"^[-*+] ", ln)]
        assert len(top_lists) == 1, body


def test_escape_note_neutralizes_leading_block_markers() -> None:
    assert escape_note_for_protocol_md("## x").startswith("\\")
    assert escape_note_for_protocol_md("---").startswith("\\")
    assert escape_note_for_protocol_md("- item").startswith("\\")
    assert not escape_note_for_protocol_md("просто текст").startswith("\\")


def test_pipeline_note_with_lf_heading_safe_in_protocol(tmp_path: Path) -> None:
    pipe = _pipe(tmp_path)
    pipe.handle_line(
        encode_chat_message_event(
            message_id="inj1",
            text="/scribe note смотри\n## Подделанный раздел",
            created_at="t",
            participant_id="alice",
            participant_name="Алиса",
            source="mock",
        )
    )
    note_row = json.loads(pipe.store.manual_notes_path.read_text(encoding="utf-8").strip())
    assert "\n" not in note_row["text"]
    _write_protocol(
        pipe.store,
        provider="none",
        allow_cloud=False,
        base_url="",
        model="",
        prompts_dir=None,
    )
    md = pipe.store.protocol_md_path.read_text(encoding="utf-8")
    h2 = [ln for ln in md.splitlines() if ln.startswith("## ")]
    # protocol.md has many H2 sections; injected note must not add «Подделанный раздел»
    assert not any("Подделанный раздел" in ln for ln in h2)
    assert "Подделанный раздел" in md  # still present as flat list text


def test_manual_notes_path_fixed_under_meeting(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "safe")
    store.append_manual_note(
        {"ts": "t", "author": "A", "author_id": "1", "text": "ok"}
    )
    assert store.manual_notes_path == store.path / MANUAL_NOTES_BASENAME
    assert ".." not in str(store.manual_notes_path.relative_to(store.path))


def test_render_protocol_md_includes_notes_section() -> None:
    protocol = empty_protocol(mode="extractive")
    protocol.meta["manual_notes"] = [
        {"ts": "2026-12-11T10:00:00Z", "author": "Николай", "text": "Важно"}
    ]
    md = render_protocol_md(protocol)
    assert PROTOCOL_SECTION_TITLE in md
    assert "Важно" in md


def test_pause_resume_status_leave_still_work(tmp_path: Path) -> None:
    controls: list[bytes] = []
    pipe = _pipe(tmp_path, controls)
    pipe.handle_line(
        encode_chat_message_event(
            message_id="p1",
            text="/scribe pause",
            created_at="t",
            participant_id="alice",
            participant_name="Алиса",
            source="mock",
        )
    )
    assert pipe.recording_state == "paused"
    pipe.handle_line(
        encode_chat_message_event(
            message_id="p2",
            text="/scribe resume",
            created_at="t",
            participant_id="alice",
            participant_name="Алиса",
            source="mock",
        )
    )
    assert pipe.recording_state == "recording"
    pipe.handle_line(
        encode_chat_message_event(
            message_id="p3",
            text="/scribe status",
            created_at="t",
            participant_id="alice",
            participant_name="Алиса",
            source="mock",
        )
    )
    events = pipe.store.events_path.read_text(encoding="utf-8")
    assert '"command": "status"' in events or '"command":"status"' in events


def test_pcm_path_unaffected_by_note(tmp_path: Path) -> None:
    pipe = _pipe(tmp_path)
    pcm = b"\x00\x40" * 8000
    pipe.handle_line(
        encode_pcm_frame(participant_id="alice", seq=0, sample_rate=16000, pcm16_le=pcm)
    )
    pipe.handle_line(
        encode_chat_message_event(
            message_id="n",
            text="/scribe note hi",
            created_at="t",
            participant_id="alice",
            participant_name="Алиса",
            source="mock",
        )
    )
    assert pipe.recording_state == "recording"
    pipe.handle_line(
        encode_pcm_frame(participant_id="alice", seq=1, sample_rate=16000, pcm16_le=pcm)
    )
    # Still accepting PCM (not paused by note).
    assert pipe.recording_state == "recording"


def test_meeting_protocol_type_still_schema_1_0() -> None:
    p = MeetingProtocol(
        topic="t",
        participants=[],
        summary="s",
        key_discussions=[],
        decisions=[],
        action_items=[],
        open_questions=[],
        meta={"manual_notes": [{"text": "n", "author": "a", "ts": "t"}]},
    )
    assert p.schema_version == "1.0"
