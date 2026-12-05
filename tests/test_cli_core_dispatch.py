"""CLI dispatch for protocol / simulate / meetings with unicode paths."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr.config import AsrConfig
from jazz_scribe.cli import _normalize_argv, _polish_from_asr_config, main
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.types import MeetingEvent, ParticipantRecord, TranscriptSegment


def test_normalize_argv_self_check_and_fetch() -> None:
    assert _normalize_argv(["--self-check", "--app-home", "x"]) == [
        "self-check",
        "--app-home",
        "x",
    ]
    assert _normalize_argv(["--fetch-models", "--profile", "fast"]) == [
        "fetch-models",
        "--profile",
        "fast",
    ]
    assert _normalize_argv([]) == []
    assert _normalize_argv(["simulate"]) == ["simulate"]


def test_polish_from_asr_config_respects_toggles(tmp_path: Path) -> None:
    gloss = tmp_path / "g.json"
    gloss.write_text('{"a b": "AB"}', encoding="utf-8")
    cfg = AsrConfig(
        polish=True,
        polish_numbers=False,
        polish_glossary=True,
        polish_glossary_path=str(gloss),
    )
    opts = _polish_from_asr_config(cfg, fuzzy=True)
    assert opts.numbers is False
    assert opts.glossary is True
    assert opts.fuzzy is True
    assert opts.term_map is not None
    assert opts.term_map["a b"] == "AB"


def test_simulate_and_protocol_unicode_meeting_id(tmp_path: Path) -> None:
    root = tmp_path / "встречи"
    meeting_id = "демо-ёлка-2026"
    rc = main(
        [
            "simulate",
            "--meetings-root",
            str(root),
            "--meeting-id",
            meeting_id,
            "--asr",
            "mock",
            "--protocol",
            "none",
        ]
    )
    assert rc == 0
    meeting = root / meeting_id
    assert meeting.is_dir()
    assert (meeting / "transcript.md").exists()
    assert (meeting / "protocol.md").exists()
    assert (meeting / "run_meta.json").exists()

    # Rebuild protocol via CLI on the same unicode path
    rc2 = main(
        [
            "protocol",
            "--meetings-root",
            str(root),
            "--meeting-id",
            meeting_id,
            "--provider",
            "none",
        ]
    )
    assert rc2 == 0
    proto = (meeting / "protocol.md").read_text(encoding="utf-8")
    assert proto.strip()


def test_meetings_list_marks_latest(tmp_path: Path, capsys) -> None:
    root = tmp_path / "meetings"
    store = MeetingStore(root, "сессия-α")
    store.write_meta({"ok": True})
    (root / "LATEST").write_text("сессия-α\n", encoding="utf-8")
    rc = main(["meetings", "list", "--meetings-root", str(root)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "сессия-α" in out
    assert "LATEST" in out
    assert "[latest]" in out


def test_meetings_purge_refuses_without_yes(tmp_path: Path, capsys) -> None:
    root = tmp_path / "meetings"
    MeetingStore(root, "x")
    rc = main(
        [
            "meetings",
            "purge",
            "--meetings-root",
            str(root),
            "--meeting-id",
            "x",
        ]
    )
    assert rc == 2
    err = capsys.readouterr().err
    assert "purge_needs_yes" in err or "Отказ: purge" in err


def test_protocol_from_empty_meeting(tmp_path: Path) -> None:
    """Empty transcript still yields a protocol artifact (extractive fallback)."""
    root = tmp_path / "meetings"
    store = MeetingStore(root, "empty")
    store.append_event(
        MeetingEvent(ts="t0", type="meeting_started", detail={"mode": "test"})
    )
    store.save_participants([])
    rc = main(
        [
            "protocol",
            "--meetings-root",
            str(root),
            "--meeting-id",
            "empty",
            "--provider",
            "none",
        ]
    )
    assert rc == 0
    assert store.protocol_md_path.exists()
    data = json.loads(store.protocol_json_path.read_text(encoding="utf-8"))
    assert "topic" in data or "summary" in data or "meta" in data


def test_protocol_with_unicode_transcript(tmp_path: Path) -> None:
    root = tmp_path / "meetings"
    store = MeetingStore(root, "ru-meeting")
    store.save_participants(
        [
            ParticipantRecord(
                id="иван",
                name="Иван Петров",
                joined_at="t0",
                left_at=None,
                rejoin_count=0,
            )
        ]
    )
    store.append_transcript_segment(
        TranscriptSegment(
            ts_start="t1",
            ts_end="t2",
            participant_id="иван",
            participant_name="Иван Петров",
            text="Решили деплоить пятнадцатое декабря в Салют Джаз",
            engine="mock",
            model="n/a",
            raw_text="Решили деплоить пятнадцатое декабря в Салют Джаз",
        )
    )
    rc = main(
        [
            "protocol",
            "--meetings-root",
            str(root),
            "--meeting-id",
            "ru-meeting",
            "--provider",
            "none",
        ]
    )
    assert rc == 0
    md = store.protocol_md_path.read_text(encoding="utf-8")
    assert "Иван" in md or "депло" in md.casefold() or len(md) > 20
