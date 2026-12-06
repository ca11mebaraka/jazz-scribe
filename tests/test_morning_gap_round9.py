"""A new live folder is not announced as a resumed meeting."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from jazz_scribe.asr import AsrConfig
from jazz_scribe.live import meeting_folder_has_history, resume_notice, run_live
from jazz_scribe.meeting_store import MeetingStore


def test_fresh_store_on_cyrillic_path_is_not_a_resume(tmp_path: Path) -> None:
    root = tmp_path / "Документы Jazz"
    store = MeetingStore(root, "новая встреча")
    # MeetingStore creates an empty transcript.md. Existence alone is not history.
    assert store.transcript_md_path.is_file()
    assert store.transcript_md_path.read_text(encoding="utf-8").strip() == ""
    assert meeting_folder_has_history(store.path) is False
    assert resume_notice("новая встреча", root) is None


def test_prior_transcript_or_roster_is_a_resume(tmp_path: Path) -> None:
    root = tmp_path / "Документы Jazz"
    store = MeetingStore(root, "встреча утро")
    store.transcript_md_path.write_text("Анна: уже было\n", encoding="utf-8")
    notice = resume_notice(store.meeting_id, root)
    assert notice is not None
    assert "Продолжение той же папки" in notice
    assert store.meeting_id in notice
    assert "ОШИБКА" not in notice

    spoken = tmp_path / "только roster"
    spoken.mkdir()
    (spoken / "transcript.md").write_text(" \n", encoding="utf-8")
    (spoken / "participants.json").write_text(
        json.dumps([{"id": "анна", "name": "Анна"}], ensure_ascii=False),
        encoding="utf-8",
    )
    assert meeting_folder_has_history(spoken) is True

    broken = tmp_path / "битый meta"
    broken.mkdir()
    (broken / "participants.json").write_text("{", encoding="utf-8")
    assert meeting_folder_has_history(broken) is True

    shell = tmp_path / "пустая"
    shell.mkdir()
    (shell / "transcript.md").write_text("", encoding="utf-8")
    (shell / "participants.json").write_text("[]\n", encoding="utf-8")
    (shell / "events.jsonl").write_bytes(b"")
    assert meeting_folder_has_history(shell) is False
    assert meeting_folder_has_history(tmp_path / "нет папки") is False

    blank = tmp_path / "пробел в roster"
    blank.mkdir()
    (blank / "participants.json").write_text("  \n", encoding="utf-8")
    assert meeting_folder_has_history(blank) is True

    raw = tmp_path / "не utf"
    raw.mkdir()
    (raw / "transcript.md").write_bytes(b"\xff\xfe")
    assert meeting_folder_has_history(raw) is True
    assert resume_notice(raw.name, tmp_path) is not None


class _FakeProc:
    def __init__(self, *a, **k):
        self.args = a[0] if a else []
        self._done = False
        self.returncode = 0

    def poll(self):
        if self._done:
            return 0
        self._done = True
        return None

    def terminate(self):
        self._done = True

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self._done = True


def _patch_live(monkeypatch: pytest.MonkeyPatch, home: Path, root: Path) -> None:
    monkeypatch.setenv("JAZZ_SKIP_PREFLIGHT", "1")
    bridge = home / "bridge" / "src"
    bridge.mkdir(parents=True, exist_ok=True)
    (bridge / "index.mjs").write_text("console.log('mock-bridge');\n", encoding="utf-8")
    monkeypatch.setattr(
        "jazz_scribe.live.resolve_live_paths",
        lambda app_home=None: SimpleNamespace(
            home=home,
            bridge=home / "bridge",
            meetings_root=root,
            logs_dir=home / "logs",
            env_file=home / ".env",
            browser_dir=home / "runtime" / "browser",
            node_exe=Path(sys.executable),
            bundle=home / "bridge" / "browser" / "join_host.bundle.js",
        ),
    )
    monkeypatch.setattr("jazz_scribe.live.subprocess.Popen", _FakeProc)


def _live(
    meeting_id: str,
    *,
    capsys: pytest.CaptureFixture[str],
) -> tuple[int, str]:
    code = run_live(
        asr_config=AsrConfig(engine="mock", profile="fast"),
        meeting_id=meeting_id,
        mock=True,
        port=0,
        write_protocol_fn=lambda store, *, provider: None,
    )
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def test_run_live_prints_resume_only_when_the_folder_has_history(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "Документы Jazz"
    _patch_live(monkeypatch, tmp_path, root)

    code, text = _live("новая встреча", capsys=capsys)
    assert code == 0
    assert "Продолжение той же папки" not in text
    assert "ОШИБКА" not in text

    cases = {
        "речь": lambda folder: (folder / "transcript.md").write_text(
            "Анна: уже было\n", encoding="utf-8"
        ),
        "roster": lambda folder: (folder / "participants.json").write_text(
            json.dumps([{"id": "анна", "name": "Анна"}], ensure_ascii=False),
            encoding="utf-8",
        ),
        "чат": lambda folder: (folder / "chat.jsonl").write_text(
            '{"message_id":"m1"}\n', encoding="utf-8"
        ),
        "события": lambda folder: (folder / "events.jsonl").write_text(
            '{"type":"participant_joined"}\n', encoding="utf-8"
        ),
        "битый json": lambda folder: (folder / "participants.json").write_text(
            "{", encoding="utf-8"
        ),
        "битые байты": lambda folder: (folder / "transcript.md").write_bytes(b"\xff\xfe"),
    }
    for meeting_id, plant in cases.items():
        folder = root / meeting_id
        folder.mkdir(parents=True)
        plant(folder)
        code, text = _live(meeting_id, capsys=capsys)
        assert code == 0, meeting_id
        assert "Продолжение той же папки" in text, meeting_id
        assert meeting_id in text
        assert "ОШИБКА" not in text
