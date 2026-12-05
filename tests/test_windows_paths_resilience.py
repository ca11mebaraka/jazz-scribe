"""Windows-like paths: Cyrillic + spaces, UTF-8 writers, no-admin home."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.errors_ru import path_not_writable
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline, run_fixture_lines
from jazz_scribe.simulator import build_demo_meeting_lines
from jazz_scribe.transport import encode_pcm_frame
from jazz_scribe.types import MeetingEvent


def test_meeting_store_cyrillic_space_path(tmp_path: Path) -> None:
    root = tmp_path / "Встречи Jazz Scribe" / "данные 2026"
    root.mkdir(parents=True)
    store = MeetingStore(root, "сессия-1")
    store.write_meta({"source": "test", "note": "кириллица ✓"})
    store.append_event(
        MeetingEvent(
            ts="2026-12-06T00:00:00Z",
            type="meeting_started",
            detail={"room": "тест"},
        )
    )
    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert meta["note"].startswith("кириллица")
    assert store.path.is_dir()


def test_pipeline_handles_cyrillic_meeting_root(tmp_path: Path) -> None:
    root = tmp_path / "Мои документы" / "jazz scribe"
    asr = MockAsrEngine()
    store = run_fixture_lines(
        build_demo_meeting_lines(chunk_seconds=0.25),
        meetings_root=root,
        meeting_id="кириллица-sim",
        asr=asr,
        window_seconds=0.5,
    )
    assert store.transcript_md_path.is_file()
    text = store.transcript_md_path.read_text(encoding="utf-8")
    assert "Алиса" in text or "Боб" in text or text.strip() != ""


def test_cp1252_safe_console_helper(tmp_path: Path, monkeypatch) -> None:
    """_console must not raise on non-UTF consoles (emoji / RU names)."""
    from jazz_scribe import pipeline as pipeline_mod

    class FakeStream:
        encoding = "cp1252"

        def write(self, _s: str) -> None:
            return None

        def flush(self) -> None:
            return None

    monkeypatch.setattr(pipeline_mod.sys, "stdout", FakeStream())
    # Should not raise UnicodeEncodeError
    pipeline_mod._console("Имя: 🔴 Jazz Scribe — тест ≈ 100%")


def test_path_not_writable_ru_hint() -> None:
    err = path_not_writable(r"C:\Program Files\jazz", PermissionError(13, "denied"))
    assert "прав" in err.message.lower() or "Нет" in err.message
    assert "admin" in err.hint.lower() or "Admin" in err.hint
    assert "антивирус" in err.hint.lower()


def test_empty_and_nonzero_pcm_on_unicode_path(tmp_path: Path) -> None:
    root = tmp_path / "путь с пробелами"
    store = MeetingStore(root, "pcm")
    store.write_meta({"source": "test"})
    pipe = MeetingPipeline(store, MockAsrEngine(), window_seconds=0.25, async_asr=False)
    # empty track
    pipe.handle_line(
        encode_pcm_frame(participant_id="alice", seq=0, sample_rate=16_000, pcm16_le=b"")
    )
    # normal frame
    pipe.handle_line(
        encode_pcm_frame(
            participant_id="alice",
            seq=1,
            sample_rate=16_000,
            pcm16_le=b"\x00\x00" * 8_000,
        )
    )
    pipe.finish()
    snap = pipe.metrics_snapshot()
    assert snap["asr_errors"] == 0
