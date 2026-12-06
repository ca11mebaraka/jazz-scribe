"""Corrupt glossary, kick-then-rejoin, long solo mock, chat flood, export."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr.polish import (
    PolishOptions,
    default_polish_options,
    load_term_glossary,
    polish_asr_text,
)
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
from jazz_scribe.transport import encode_chat_message_event, encode_message, encode_pcm_frame


def test_broken_and_empty_glossary_keep_builtin_terms(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("JAZZ_SCRIBE_GLOSSARY_FILE", raising=False)
    monkeypatch.delenv("JAZZ_GLOSSARY_FILE", raising=False)
    monkeypatch.delenv("JAZZ_SCRIBE_USER_GLOSSARY", raising=False)
    root = tmp_path / "Документы Jazz"
    root.mkdir()
    samples = {
        "битый-глоссарий.json": "{",
        "битый-глоссарий.toml": "[[[",
        "пустой.json": "",
        "пустой.toml": "",
        "пустой-объект.json": "{}",
    }
    raw = "салют джаз на связи"
    for name, body in samples.items():
        path = root / name
        path.write_text(body, encoding="utf-8")
        terms = load_term_glossary(path)
        assert terms["салют джаз"] == "СалютДжаз"
        opts = default_polish_options(
            glossary_path=path,
            include_user_glossary=False,
            project_dir=root,
        )
        assert "СалютДжаз" in polish_asr_text(raw, options=opts)

    binary = root / "битые-байты.json"
    binary.write_bytes(b"\xff\xfe{")
    terms = load_term_glossary(binary)
    assert terms["салют джаз"] == "СалютДжаз"
    opts = default_polish_options(
        glossary_path=binary,
        include_user_glossary=False,
    )
    assert "СалютДжаз" in polish_asr_text(raw, options=opts)


def _event(ts: str, typ: str, pid: str, name: str | None = None) -> bytes:
    payload: dict[str, object] = {"ts": ts, "type": typ, "participant_id": pid}
    if name is not None:
        payload["participant_name"] = name
    if typ == "kicked":
        payload["detail"] = {"reason": "kicked"}
    return encode_message("event", payload)


def test_kick_marks_left_so_the_next_join_is_a_rejoin(tmp_path: Path) -> None:
    root = tmp_path / "Документы Jazz"
    store = MeetingStore(root, "встреча утро")
    pipe = MeetingPipeline(
        store,
        _SilentAsr(),
        window_seconds=0.5,
        async_asr=False,
        polish=PolishOptions(enabled=False),
        chat_commands=ChatCommandsConfig(allow="any"),
        chat_source="mock",
    )
    ts = "2026-12-07T08:00:00Z"
    pipe.handle_line(_event(ts, "participant_joined", "анна", "Анна"))
    pipe.handle_line(_event(ts, "kicked", "анна", "Анна"))
    row = store.read_participants_raw()[0]
    assert row["left_at"], row
    pipe.handle_line(_event(ts, "participant_joined", "анна", "Анна Петрова"))
    row = store.read_participants_raw()[0]
    assert row["rejoin_count"] == 1
    assert not row.get("left_at")
    assert row["name"] == "Анна Петрова"
    root_repo = Path(__file__).resolve().parents[1]
    page = (root_repo / "bridge" / "browser" / "join_host.mjs").read_text(encoding="utf-8")
    session = (root_repo / "bridge" / "src" / "sdk_session.mjs").read_text(encoding="utf-8")
    assert 'handleEvent(room.event$, "kicked"' in page
    assert "pendingKick" in page
    assert "room.localParticipant?.get" in page
    assert '"kicked"' in session


_WINDOWS = 90
_CHAT_N = 300
_SPEAKER = "Ёлкин & <b>"


class _SoloAsr:
    name = "mock"
    model = "fixture-v1"
    cpu_threads = 1

    def __init__(self, lines: list[str]) -> None:
        self.lines = lines
        self.i = 0

    def set_profile(self, profile: str) -> None:
        return None

    def transcribe(self, segment: object) -> str:
        text = self.lines[self.i]
        self.i += 1
        return text


def test_solo_ninety_windows_chat_flood_kick_and_cyrillic_export(tmp_path: Path) -> None:
    """Accelerated 90-minute solo: one window per minute, mock ASR, no 90 min of PCM."""
    root = tmp_path / "Документы Jazz"
    store = MeetingStore(root, "соло доклад")
    lines = [f"минута {i} соло доклад" for i in range(1, _WINDOWS + 1)]
    lines[0] = "решили начать доклад"
    asr = _SoloAsr(lines + ["решили закончить доклад"])
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=0.5,
        async_asr=False,
        polish=PolishOptions(enabled=False),
        chat_commands=ChatCommandsConfig(allow="any"),
        chat_source="mock",
    )
    ts = "2026-12-07T08:00:00Z"
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": ts,
                "type": "meeting_started",
                "detail": {"mode": "mock", "meeting_minutes": 90, "accelerated": True},
            },
        )
    )
    pipe.handle_line(_event(ts, "participant_joined", "елкин", _SPEAKER))
    pcm = tone_pcm(16_000, 0.5)
    for seq in range(_WINDOWS):
        pipe.handle_line(
            encode_pcm_frame(
                participant_id="елкин",
                seq=seq,
                sample_rate=16_000,
                pcm16_le=pcm,
            )
        )
    for i in range(_CHAT_N):
        pipe.handle_line(
            encode_chat_message_event(
                message_id=f"solo-chat-{i}",
                text=f"реплика чата {i}",
                created_at=ts,
                participant_id="елкин",
                participant_name=_SPEAKER,
                source="mock",
            )
        )
    pipe.handle_line(
        encode_chat_message_event(
            message_id="solo-chat-tail",
            text=("я" * DEFAULT_TEXT_MAX) + "ХВОСТ",
            created_at=ts,
            participant_id="елкин",
            participant_name=_SPEAKER,
            source="mock",
        )
    )
    pipe.handle_line(_event(ts, "kicked", "елкин", _SPEAKER))
    kicked = store.read_participants_raw()[0]
    assert kicked["left_at"]
    pipe.handle_line(_event(ts, "participant_joined", "елкин", _SPEAKER))
    pipe.handle_line(
        encode_pcm_frame(
            participant_id="елкин",
            seq=_WINDOWS,
            sample_rate=16_000,
            pcm16_le=pcm,
        )
    )
    pipe.finish()

    texts = [row["text"] for row in store.read_transcript_segments()]
    assert texts[0] == "решили начать доклад"
    assert texts[-1] == "решили закончить доклад"
    assert len(texts) == _WINDOWS + 1
    assert "минута 90 соло доклад" in texts
    chat = store.chat_md_path.read_text(encoding="utf-8")
    assert "реплика чата 0" in chat
    assert f"реплика чата {_CHAT_N - 1}" in chat
    assert "ХВОСТ" not in chat
    assert "…" in chat
    row = store.read_participants_raw()[0]
    assert row["rejoin_count"] == 1
    assert row["name"] == _SPEAKER
    assert not row.get("left_at")

    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=store.read_transcript_lines(),
        participants=store.read_participants_raw(),
    )
    md = render_protocol_md(protocol)
    html = render_protocol_html(protocol)
    js = render_protocol_json(protocol)
    export = root / "отчёты встречи"
    export.mkdir()
    (export / "protocol.md").write_text(md, encoding="utf-8")
    (export / "protocol.html").write_text(html, encoding="utf-8")
    (export / "protocol.json").write_text(js, encoding="utf-8")
    decision_blob = " ".join(d.text for d in protocol.decisions)
    assert "начать доклад" in decision_blob
    assert "закончить доклад" in decision_blob
    assert _SPEAKER in md
    assert _SPEAKER in js
    assert "Ёлкин &amp; &lt;b&gt;" in html
    assert "Ёлкин & <b>" not in html
    assert "\\u04" not in js


def test_control_char_meeting_id_is_not_the_current_directory() -> None:
    from jazz_scribe.session_id import sanitize_meeting_folder_name

    once = sanitize_meeting_folder_name(".\x08")
    assert once == "meeting"
    assert once != "."
    assert sanitize_meeting_folder_name(once) == once
    assert sanitize_meeting_folder_name(".") == "meeting"
    assert sanitize_meeting_folder_name("...") == "meeting"
    kept = sanitize_meeting_folder_name("Анна.")
    assert kept == "Анна"
    assert sanitize_meeting_folder_name(kept) == kept
    for raw, expected in (("Анна...", "Анна"), ("CON...", "meeting"), (".\x08.", "meeting")):
        once = sanitize_meeting_folder_name(raw)
        assert once == expected
        assert sanitize_meeting_folder_name(once) == once


class _SilentAsr:
    name = "mock"
    model = "fixture-v1"
    cpu_threads = 1

    def set_profile(self, profile: str) -> None:
        return None

    def transcribe(self, segment: object) -> str:
        return ""
