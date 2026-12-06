"""Direct unit coverage for secret_scrub helpers used by privacy / crash paths."""

from __future__ import annotations

from pathlib import Path

import pytest

from jazz_scribe.secret_scrub import (
    sanitize_meeting_title,
    scan_artifacts_for_secrets,
    scrub_argv,
    scrub_exception,
    scrub_mapping,
    scrub_text,
)


def test_scrub_text_assignments_and_url_psw(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JAZZ_SDK_KEY", "abcd-secret-value")
    text = scrub_text("JAZZ_SDK_KEY=abcd-secret-value room?psw=hunter2&x=1")
    assert "abcd-secret-value" not in text
    assert "hunter2" not in text
    assert "***" in text


def test_scrub_argv_hides_password_flags() -> None:
    out = scrub_argv(
        ["live", "--password", "s3cret", "--token=tok123", "--room", "ok"]
    )
    assert out == ["live", "--password", "***", "--token=***", "--room", "ok"]


def test_scrub_mapping_redacts_nested_keys() -> None:
    out = scrub_mapping(
        {
            "ok": True,
            "api_key": "leak",
            "nested": [{"Authorization": "Bearer x"}],
            "note": "plain",
        }
    )
    assert out["ok"] is True
    assert out["api_key_present"] is True
    assert out["api_key_length"] == len("leak")
    assert "api_key" not in out
    assert out["nested"][0]["Authorization_present"] is True
    assert out["note"] == "plain"


def test_scrub_exception_and_scan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JAZZ_ROOM_PASSWORD", "room-leak-xyz")
    msg = scrub_exception(RuntimeError("fail room-leak-xyz"))
    assert "room-leak-xyz" not in msg
    dirty = tmp_path / "events.jsonl"
    dirty.write_text("password=room-leak-xyz\n", encoding="utf-8")
    hits = scan_artifacts_for_secrets(tmp_path, secrets=["room-leak-xyz"])
    assert hits == ["events.jsonl"]
    assert scan_artifacts_for_secrets(tmp_path, secrets=[]) == []


def test_sanitize_meeting_title_strips_controls_and_traversal() -> None:
    cleaned = sanitize_meeting_title("a/../b\x00c")
    assert ".." not in cleaned
    assert "/" not in cleaned
    assert "\x00" not in cleaned
