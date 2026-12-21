"""CLI on Cyrillic paths: restart, doctor, selftest report, broken model pack."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from jazz_scribe.asr.whisper_store import missing_model_files
from jazz_scribe.cli import main
from jazz_scribe.errors_ru import EXIT_OK, EXIT_USAGE
from jazz_scribe.selftest.report import SelftestReport, write_report_json, write_report_md

_SDK = "sdk-key-round8-NOT-A-SECRET"
_ROOM = "room-pass-round8-NOT-A-SECRET"


def _plant_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JAZZ_SDK_KEY", _SDK)
    monkeypatch.setenv("JAZZ_ROOM_PASSWORD", _ROOM)


def _assert_clean(text: str) -> None:
    assert _SDK not in text
    assert _ROOM not in text
    assert "Traceback" not in text


def test_simulate_twice_keeps_transcript_chat_roster_and_protocol(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "Документы Jazz"
    meeting_id = "встреча утро"
    args = [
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
    assert main(args) == EXIT_OK
    folder = root / meeting_id
    transcript = (folder / "transcript.md").read_text(encoding="utf-8")
    chat = (folder / "chat.md").read_text(encoding="utf-8")
    protocol = (folder / "protocol.md").read_text(encoding="utf-8")
    roster = json.loads((folder / "participants.json").read_text(encoding="utf-8"))
    assert "Алиса" in transcript
    assert "привет из симулятора" in chat
    assert "Решения" in protocol
    names = {row["name"]: int(row["rejoin_count"]) for row in roster}
    assert names["Алиса"] == 0
    assert names["Боб"] == 1

    assert main(args) == EXIT_OK
    transcript2 = (folder / "transcript.md").read_text(encoding="utf-8")
    chat_jsonl = (folder / "chat.jsonl").read_text(encoding="utf-8")
    roster2 = json.loads((folder / "participants.json").read_text(encoding="utf-8"))
    protocol2 = (folder / "protocol.md").read_text(encoding="utf-8")
    assert transcript in transcript2
    assert len(transcript2) > len(transcript)
    assert chat_jsonl.count("sim-chat-1") == 1
    assert "привет из симулятора" in (folder / "chat.md").read_text(encoding="utf-8")
    names2 = {row["name"]: int(row["rejoin_count"]) for row in roster2}
    # Alice never left; a second simulate of the same live id is not a rejoin.
    assert names2["Алиса"] == 0
    assert names2["Боб"] >= 1
    assert "Решения" in protocol2
    _assert_clean(capsys.readouterr().out + capsys.readouterr().err)


def test_protocol_missing_folder_on_cyrillic_path_is_usage_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _plant_secrets(monkeypatch)
    root = tmp_path / "Документы Jazz"
    missing = root / "нет такой встречи"
    rc = main(
        [
            "protocol",
            str(missing),
            "--provider",
            "none",
            "--meetings-root",
            str(root),
        ]
    )
    assert rc == EXIT_USAGE
    err = capsys.readouterr().err
    assert "Документы Jazz" in err
    assert "нет такой встречи" in err
    assert "папка встречи не найдена" in err
    _assert_clean(err)


def test_doctor_json_reports_microphone_and_hides_secret(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _plant_secrets(monkeypatch)
    home = tmp_path / "Users" / "Иван Петров" / "Документы Jazz" / "jazz-scribe portable"
    home.mkdir(parents=True)
    rc = main(
        [
            "doctor",
            "--json",
            "--no-network",
            "--app-home",
            str(home),
        ]
    )
    out = capsys.readouterr().out
    report = json.loads(out)
    assert isinstance(rc, int)
    assert "Иван Петров" in report["app_home"]
    assert "jazz-scribe portable" in report["app_home"]
    mic = next(c for c in report["checks"] if c["id"] == "microphone")
    assert mic["status"] == "info"
    assert "микрофон" in mic["message"]
    assert "не зондируется" in mic["message"]
    _assert_clean(out)


def test_selftest_report_on_spaced_path_omits_secrets(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _plant_secrets(monkeypatch)
    out = tmp_path / "Результаты тестов" / "selftest offline"
    rc = main(
        [
            "selftest",
            "--mode",
            "offline",
            "--perfect-hyp",
            "--corpus",
            "smoke_ru",
            "--out-dir",
            str(out),
            "--asr",
            "mock",
        ]
    )
    assert rc == EXIT_OK
    blob = ""
    for name in ("selftest-report.json", "selftest-report.md"):
        text = (out / name).read_text(encoding="utf-8")
        assert text.strip()
        blob += text
    printed = capsys.readouterr().out
    assert "pass=" in printed
    _assert_clean(blob + printed)

    leaked = SelftestReport(
        mode="offline",
        notes=[f"join ?psw=SuperSecret99 {_ROOM}"],
        failed_checks=[f"password={_ROOM}"],
        metrics={"wer": 0.0},
    )
    write_report_json(leaked, out / "selftest-report.json")
    write_report_md(leaked, out / "selftest-report.md")
    written = (out / "selftest-report.json").read_text(encoding="utf-8")
    written += (out / "selftest-report.md").read_text(encoding="utf-8")
    assert "SuperSecret99" not in written
    assert _ROOM not in written
    assert "psw=***" in written


def test_empty_tokenizer_on_cyrillic_model_dir_is_incomplete(tmp_path: Path) -> None:
    empty = tmp_path / "Модели ASR" / "пустая модель"
    empty.mkdir(parents=True)
    (empty / "model.bin").write_bytes(b"")
    missing = missing_model_files(empty)
    assert "model.bin" in missing
    assert "tokenizer.json" in missing

    junk = tmp_path / "Модели ASR" / "битая модель"
    junk.mkdir()
    (junk / "model.bin").write_bytes(b"not-a-whisper-pack")
    (junk / "config.json").write_text("{}", encoding="utf-8")
    (junk / "tokenizer.json").write_bytes(b"")
    (junk / "vocabulary.txt").write_bytes("а".encode())
    missing_junk = missing_model_files(junk)
    assert "model.bin" not in missing_junk
    assert "tokenizer.json" in missing_junk
    assert "vocabulary.*" not in missing_junk
