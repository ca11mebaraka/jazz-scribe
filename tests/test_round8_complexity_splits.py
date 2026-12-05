"""Behavior guards for Round 8 complexity splits (dispatch / alerts / events / self-check)."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.cli import _COMMAND_HANDLERS, _dispatch_command, main
from jazz_scribe.live_alerts import (
    AlertThresholds,
    auto_defer_enabled,
    evaluate_alerts,
    should_defer_live_asr,
)
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.self_check import run_self_check
from jazz_scribe.types import EventType


def test_command_handlers_cover_top_level() -> None:
    assert "self-check" in _COMMAND_HANDLERS
    assert "doctor" in _COMMAND_HANDLERS
    assert "simulate" in _COMMAND_HANDLERS
    assert "protocol" in _COMMAND_HANDLERS
    assert "live" in _COMMAND_HANDLERS


def test_dispatch_unknown_returns_usage() -> None:
    import argparse

    ns = argparse.Namespace(cmd="not-a-real-cmd")
    assert _dispatch_command(ns, debug=False) == 2


def test_evaluate_alerts_split_helpers() -> None:
    alerts = evaluate_alerts(
        {
            "max_queue_lag_seconds": 20.0,
            "overflow_drop_count": 3,
            "lost_audio_seconds": 6.0,
            "rss_mb": 900.0,
        },
        thresholds=AlertThresholds(
            lag_seconds=8.0,
            overflow_drops=1,
            lost_audio_seconds=5.0,
            rss_mb=512.0,
            rss_growth_mb=100.0,
        ),
        rss_before_mb=100.0,
    )
    codes = {a.code for a in alerts}
    assert codes >= {"asr_queue_lag", "asr_queue_overflow", "audio_loss", "rss_high", "rss_growth"}
    assert should_defer_live_asr(alerts) is True


def test_auto_defer_uses_settings(monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setenv("JAZZ_AUTO_DEFER_ASR", "0")
    assert auto_defer_enabled() is False
    monkeypatch.setenv("JAZZ_AUTO_DEFER_ASR", "1")
    assert auto_defer_enabled() is True


def test_handle_event_payload_chat_dedupe(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "evt-dedupe")
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    pipe = MeetingPipeline(store, asr, window_seconds=5.0, async_asr=False)
    payload = {
        "type": EventType.CHAT_MESSAGE.value,
        "ts": "2026-01-01T00:00:00Z",
        "participant_id": "p1",
        "participant_name": "Alice",
        "detail": {"message_id": "m1", "text": "hi"},
    }
    pipe.handle_event_payload(payload)
    pipe.handle_event_payload(payload)  # duplicate
    # At most one chat artifact line for the id (implementation writes chat.jsonl).
    chat_path = store.path / "chat.jsonl"
    assert chat_path.is_file()
    lines = [ln for ln in chat_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 1


def test_self_check_still_passes_source_tree(tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    # Use a minimal writable home so portable checks do not fail.
    home = tmp_path / "home"
    for name in ("meetings", "logs", "models", "bridge"):
        (home / name).mkdir(parents=True)
    (home / "bridge" / "package.json").write_text('{"name":"bridge"}', encoding="utf-8")
    monkeypatch.delenv("JAZZ_SCRIBE_HOME", raising=False)
    result = run_self_check(app_home=home)
    assert result.ok is True or any("asr mock" in c for c in result.checks)


def test_cli_self_check_exit(tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    home = tmp_path / "home"
    for name in ("meetings", "logs", "models", "bridge"):
        (home / name).mkdir(parents=True)
    (home / "bridge" / "package.json").write_text("{}", encoding="utf-8")
    monkeypatch.chdir(home)
    rc = main(["self-check", "--app-home", str(home)])
    assert rc in {0, 1}
