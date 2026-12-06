"""Round 3 gaps: console code pages, Ctrl+C, scribe junk, disk, rollback, ASR, names."""

from __future__ import annotations

import errno
import threading
from datetime import datetime
from pathlib import Path

import pytest

from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.chat_sanitize import sanitize_display_name
from jazz_scribe.disk_util import rotate_log_file
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline, _console
from jazz_scribe.scribe_commands import ChatCommandsConfig, ScribeCommandHandler
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.session_id import allocate_session_id, sanitize_meeting_folder_name


class _FlakyAsr(MockAsrEngine):
    def __init__(self) -> None:
        super().__init__(phrases={"*": ["после падения"]})
        self.calls = 0

    def transcribe(self, segment: AudioSegment) -> str:
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("asr crashed")
        return super().transcribe(segment)


class _StrictConsole:
    def __init__(self, encoding: str) -> None:
        self.encoding = encoding
        self.buf: list[str] = []

    def write(self, text: str) -> int:
        text.encode(self.encoding)
        self.buf.append(text)
        return len(text)

    def flush(self) -> None:
        return None


@pytest.mark.parametrize("encoding", ["cp866", "cp1251"])
def test_console_roundtrip_on_oem_and_ansi(encoding: str, monkeypatch: pytest.MonkeyPatch) -> None:
    stream = _StrictConsole(encoding)
    monkeypatch.setattr("sys.stdout", stream)
    _console("Имя: 🔴 Jazz — тест ≈ 100% «Анна»")
    assert stream.buf
    line = stream.buf[0]
    assert "Анна" in line
    assert "🔴" not in line
    line.encode(encoding)


def test_ctrl_c_during_wait_returns_for_shutdown(monkeypatch: pytest.MonkeyPatch) -> None:
    from jazz_scribe.live import _wait_bridge

    class _Bridge:
        def poll(self) -> None:
            return None

    def _interrupt(*_a: object, **_k: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr("jazz_scribe.live.time.sleep", _interrupt)
    code, died = _wait_bridge(_Bridge(), threading.Event())  # type: ignore[arg-type]
    assert code == 0
    assert died is False


def test_scribe_specials_do_not_pause_or_leave() -> None:
    handler = ScribeCommandHandler(ChatCommandsConfig(allow="any"))
    junk = (
        "/scribe pause; rm -rf /",
        "/scribe pause\x00",
        "/scribe pause\n/scribe leave confirm",
        "/scribe leave confirm now",
        "/scribe status <script>alert(1)</script>",
        "/scribe `reboot`",
    )
    for text in junk:
        decision = handler.handle(text, participant_id="p1", participant_name="Анна")
        assert decision is not None
        assert decision.accepted is False
        assert decision.effect == "none"
        assert handler._leave.participant_key is None
    ok = handler.handle("  /scribe   pause  ", participant_id="p1", participant_name="Анна")
    assert ok is not None and ok.accepted is True and ok.effect == "pause"


def test_rotate_keeps_log_when_disk_is_full(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "Документы Jazz" / "jazz-scribe.log"
    log.parent.mkdir()
    payload = "журнал Анны\n".encode() * 20
    log.write_bytes(payload)
    original = Path.replace

    def _no_space(self: Path, target: Path) -> Path:
        if self == log:
            raise OSError(errno.ENOSPC, "No space left on device")
        return original(self, target)

    monkeypatch.setattr(Path, "replace", _no_space)
    assert rotate_log_file(log, max_bytes=10, backups=2) is False
    assert log.read_bytes() == payload


def test_updater_rolls_back_when_install_fails() -> None:
    script = Path(__file__).resolve().parents[1] / "scripts" / "update-jazz-scribe.ps1"
    text = script.read_text(encoding="utf-8")
    func = text.index("function Invoke-Rollback")
    catch = text.index("Ошибка установки, откат")
    between = text[catch:func]
    call_at = between.index("Invoke-Rollback -InstallDir")
    assert between.index("throw", call_at) > call_at
    body = text[func : text.index("# --- Main", func)]
    added = body.index('Action -eq "added"')
    added_branch = body[added : added + 220]
    assert "Remove-Item" in added_branch
    assert "Copy-Item -LiteralPath $bak" in body


def test_asr_restarts_after_one_crash(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path / "Документы Jazz", "сессия")
    asr = _FlakyAsr()
    pipe = MeetingPipeline(store, asr, window_seconds=1.0, async_asr=False)
    pcm = b"\x00\x10" * 8000
    segment = AudioSegment("p1", 0, 1, 16_000, pcm)
    pipe._transcribe_and_flush(segment)
    pipe._transcribe_and_flush(segment)
    assert asr.calls == 2
    assert pipe.metrics_snapshot()["asr_errors"] == 1
    texts = [row.get("text") for row in store.read_transcript_segments()]
    assert texts == ["после падения"]
    assert "asr_error" in store.events_path.read_text(encoding="utf-8")


def test_long_room_and_participant_names_stay_bounded() -> None:
    room = "Комната совещания " + ("оченьдлинноеназвание" * 30)
    when = datetime(2026, 12, 7, 7, 0, 0)
    session = allocate_session_id(room=room, when=when)
    assert session == "2026-12-07_07-00-00_live"
    ascii_room = "room-" + ("a" * 80)
    ascii_id = allocate_session_id(room=ascii_room, when=when)
    prefix = "2026-12-07_07-00-00_"
    assert ascii_id.startswith(prefix)
    assert len(ascii_id[len(prefix) :]) == 40

    folder = sanitize_meeting_folder_name(room)
    assert folder.startswith("Комната совещания")
    assert len(folder) <= 120
    assert "<" not in folder

    raw = "Анна\n\x00 <script>alert(1)</script> " + ("я" * 500)
    name = sanitize_display_name(raw)
    assert len(name) <= 120
    assert "<script" not in name
    assert "\n" not in name
    assert "\x00" not in name
    twin = sanitize_display_name(raw + "хвост")
    assert name == twin
