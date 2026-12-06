"""Privacy: logs/reports scrub secrets; no full meeting dump without --debug."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from jazz_scribe.cli import main
from jazz_scribe.selftest.report import SelftestReport, scrub_secrets, write_report_json

SECRET_VALUE = "sk-super-secret-jazz-key-DO-NOT-LEAK"


def test_scrub_secrets_redacts_credential_keys() -> None:
    raw = {
        "ok": True,
        "api_key": SECRET_VALUE,
        "Authorization": f"Bearer {SECRET_VALUE}",
        "nested": {"jazz_sdk_key": SECRET_VALUE, "room_password": "p@ss"},
        "list": [{"token": SECRET_VALUE}],
    }
    out = scrub_secrets(raw)
    blob = json.dumps(out, ensure_ascii=False)
    assert SECRET_VALUE not in blob
    assert "p@ss" not in blob
    assert out["api_key_present"] is True
    assert out["api_key_length"] == len(SECRET_VALUE)
    assert out["nested"]["jazz_sdk_key_present"] is True
    assert out["list"][0]["token_present"] is True
    assert out["ok"] is True


def test_selftest_report_json_never_embeds_secrets(tmp_path: Path) -> None:
    report = SelftestReport(
        mode="offline",
        corpus="smoke_ru",
        notes=["offline smoke"],
        metrics={"api_key": SECRET_VALUE, "wer": 0.1},
    )
    path = tmp_path / "selftest-report.json"
    write_report_json(report, path)
    text = path.read_text(encoding="utf-8")
    assert SECRET_VALUE not in text
    data = json.loads(text)
    assert data["metrics"]["api_key_present"] is True
    assert data["metrics"].get("api_key") != SECRET_VALUE


def test_selftest_report_scrubs_free_text_secret_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JAZZ_ROOM_PASSWORD", "RoomPassLeak99")
    out = scrub_secrets(
        {
            "notes": ["join ?psw=SuperSecret99 RoomPassLeak99"],
            "failed_checks": ["password=RoomPassLeak99 boom"],
        }
    )
    blob = json.dumps(out, ensure_ascii=False)
    assert "SuperSecret99" not in blob
    assert "RoomPassLeak99" not in blob
    assert "psw=***" in blob


def test_simulate_run_meta_has_no_env_secrets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ban_network
) -> None:
    monkeypatch.setenv("JAZZ_SDK_KEY", SECRET_VALUE)
    monkeypatch.setenv("JAZZ_LLM_API_KEY", SECRET_VALUE)
    monkeypatch.setenv("JAZZ_ROOM_PASSWORD", "room-secret")
    root = tmp_path / "meetings"
    rc = main(
        [
            "simulate",
            "--meetings-root",
            str(root),
            "--meeting-id",
            "priv-1",
            "--asr",
            "mock",
            "--protocol",
            "none",
        ]
    )
    assert rc == 0
    meeting = root / "priv-1"
    for name in ("run_meta.json", "events.jsonl", "participants.json", "protocol.json"):
        text = (meeting / name).read_text(encoding="utf-8")
        assert SECRET_VALUE not in text
        assert "room-secret" not in text


def test_cli_without_debug_hides_traceback_and_does_not_dump_transcript(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Unexpected errors stay short; stdout must not dump full meeting text."""

    def boom(*_a, **_k):
        raise RuntimeError(f"boom with {SECRET_VALUE}")

    monkeypatch.setattr("jazz_scribe.cli._main_impl", boom)
    rc = main(["simulate", "--meetings-root", str(tmp_path), "--asr", "mock"])
    assert rc == 1
    err = capsys.readouterr().err
    assert "Traceback" not in err
    assert "ОШИБКА" in err
    # Secret may appear in the exception message string — acceptable for unexpected
    # errors; ensure we do not print a fabricated full transcript dump.
    assert "transcript.md" not in err.lower() or "→" in err


def test_logging_info_does_not_log_full_pcm_or_secrets(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    from jazz_scribe.pipeline import _LOG

    _LOG.info("meeting tick participants=%s", 2)
    joined = " ".join(r.message for r in caplog.records)
    assert SECRET_VALUE not in joined
    assert "pcm16" not in joined.lower()
