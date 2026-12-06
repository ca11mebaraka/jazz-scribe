"""Round 13: hostile names, meeting ids, chat, configs, and glossaries.

Unicode, controls, bidi overrides, and very long strings must not crash
and must stay stable on a second pass.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from jazz_scribe.asr.polish import load_term_glossary
from jazz_scribe.chat_sanitize import sanitize_chat_text, sanitize_display_name
from jazz_scribe.chat_store import chat_record_from_event_detail
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.session_id import sanitize_meeting_folder_name
from jazz_scribe.settings import _read_toml

_ALPHABET = (
    "АннаЁлка Иван\t\n"
    "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u200e\u200f\u061c"
    "\x00\x01\x08\x1b\x7f"
    "<>:\"/\\|?*"
    "אاA.-_ "
)
_BIDI = set("\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
_HOSTILE = st.text(alphabet=_ALPHABET, max_size=6_000)


def _no_controls(value: str, *, keep: str = "") -> bool:
    allowed = set(keep)
    return all(ord(ch) >= 32 or ch in allowed for ch in value)


@settings(max_examples=40, deadline=None)
@given(_HOSTILE)
def test_display_name_stays_idempotent_without_bidi(raw: str) -> None:
    name = sanitize_display_name(raw)
    assert sanitize_display_name(name) == name
    assert 1 <= len(name) <= 120
    assert _no_controls(name)
    assert not any(ch in _BIDI for ch in name)


@settings(max_examples=40, deadline=None)
@given(_HOSTILE)
def test_chat_text_stays_idempotent_without_bidi(raw: str) -> None:
    text = sanitize_chat_text(raw)
    assert sanitize_chat_text(text) == text
    assert len(text) <= 4_000
    assert "\x00" not in text
    assert _no_controls(text, keep="\t\n")
    assert not any(ch in _BIDI for ch in text)


@settings(max_examples=30, deadline=None)
@given(_HOSTILE)
def test_meeting_folder_stays_idempotent(raw: str) -> None:
    folder = sanitize_meeting_folder_name(raw)
    assert folder == sanitize_meeting_folder_name(folder)
    assert 1 <= len(folder) <= 120
    assert not folder.endswith((".", " ", "-"))
    assert "\x00" not in folder
    assert "/" not in folder and "\\" not in folder and ".." not in folder


@settings(max_examples=20, deadline=None)
@given(st.binary(max_size=400))
def test_settings_toml_bytes_never_raise(data: bytes) -> None:
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "jazz-scribe.toml"
        path.write_bytes(data)
        loaded = _read_toml(path)
        assert isinstance(loaded, dict)


def test_broken_glossary_keeps_builtin_term() -> None:
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "terms.json"
        path.write_bytes(b"\xff\xfe{not-json")
        loaded = load_term_glossary(path)
        assert loaded["салют джаз"] == "СалютДжаз"


@settings(max_examples=20, deadline=None)
@given(_HOSTILE, _HOSTILE)
def test_glossary_json_never_raises(key: str, value: str) -> None:
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "terms.json"
        path.write_text(json.dumps({key: value}, ensure_ascii=False), encoding="utf-8")
        loaded = load_term_glossary(path)
        assert isinstance(loaded, dict)
        assert "салют джаз" in loaded or loaded


@settings(max_examples=15, deadline=None)
@given(_HOSTILE, _HOSTILE)
def test_chat_markdown_drops_controls_and_bidi(name: str, text: str) -> None:
    with tempfile.TemporaryDirectory() as td:
        store = MeetingStore(Path(td), "чат-fuzz")
        record = chat_record_from_event_detail(
            ts="2026-12-07T02:40:00+03:00",
            participant_id="p-1",
            participant_name=name,
            detail={"message_id": "m-1", "text": text, "source": "sdk"},
            event_type="chat_message",
        )
        assert record is not None
        assert store.append_chat(record) is True
        md = store.chat_md_path.read_text(encoding="utf-8")
        assert "\x00" not in md
        assert not any(ch in _BIDI for ch in md)
        assert _no_controls(md, keep="\t\n")
