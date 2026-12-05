from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.display_name import (
    PREFIX_PAUSED,
    PREFIX_RECORDING,
    canonical_bot_base_name,
    format_mode_display_name,
    mode_in_name_enabled,
    prefix_chat_text,
    strip_mode_prefix,
)
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.scribe_commands import (
    ChatCommandsConfig,
    ScribeCommandHandler,
    is_bot_self_message,
)
from jazz_scribe.transport import (
    CONTROL_CHAT_SEND,
    CONTROL_SET_DISPLAY_NAME,
    decode_control_payload,
    decode_message,
)


def test_strip_and_format_mode_prefix() -> None:
    assert strip_mode_prefix("🔴 Протоколист (запись)") == "Протоколист (запись)"
    assert strip_mode_prefix("⏸ Протоколист (запись)") == "Протоколист (запись)"
    assert format_mode_display_name("Протоколист (запись)", "recording").startswith(
        PREFIX_RECORDING
    )
    paused = format_mode_display_name("Протоколист (запись)", "paused")
    assert paused.startswith(PREFIX_PAUSED)
    assert "(пауза)" in paused
    assert (
        format_mode_display_name("Протоколист (запись)", "paused", enabled=False)
        == "Протоколист (запись)"
    )


def test_mode_in_name_env_default_on() -> None:
    assert mode_in_name_enabled({}) is True
    assert mode_in_name_enabled({"JAZZ_SCRIBE_MODE_IN_NAME": "0"}) is False
    assert mode_in_name_enabled({"JAZZ_SCRIBE_MODE_IN_NAME": "false"}) is False


def test_bot_self_ignores_mode_prefix() -> None:
    assert is_bot_self_message(
        participant_id="x",
        participant_name="🔴 Протоколист (запись)",
        bot_id=None,
        bot_display_name="Протоколист (запись)",
    )
    assert is_bot_self_message(
        participant_id="x",
        participant_name="⏸ Протоколист (пауза)",
        bot_id=None,
        bot_display_name="Протоколист (запись)",
    )
    assert canonical_bot_base_name("⏹ Протоколист (выход)") == "Протоколист (запись)"
    h = ScribeCommandHandler(ChatCommandsConfig(allow="any"))
    assert (
        h.handle(
            "/scribe pause",
            participant_id="other",
            participant_name="⏸ Протоколист (пауза)",
        )
        is None
    )


def test_prefix_chat_text_mode_marker() -> None:
    assert prefix_chat_text("статус: пауза", "paused").startswith(PREFIX_PAUSED)
    assert prefix_chat_text("🔴 уже", "paused").startswith(PREFIX_PAUSED)
    assert prefix_chat_text("текст", "recording", enabled=False) == "текст"


def test_console_survives_emoji_on_legacy_stdout(monkeypatch) -> None:
    """Windows CI uses cp1252 — emoji must not crash finish()/sync_display_name."""
    from jazz_scribe import pipeline as pipe_mod

    class _Cp1252:
        encoding = "cp1252"

        def write(self, s: str) -> int:
            s.encode("cp1252")  # raises on emoji if not replaced upstream
            return len(s)

        def flush(self) -> None:
            return None

    monkeypatch.setattr(pipe_mod.sys, "stdout", _Cp1252())
    pipe_mod._console(f"[scribe] display_name request: {PREFIX_PAUSED} test")


def test_pipeline_syncs_display_name_on_pause(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("JAZZ_SCRIBE_MODE_IN_NAME", "1")
    controls: list[bytes] = []
    store = MeetingStore(tmp_path, "mode-name")
    pipe = MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy")),
        window_seconds=0.5,
        chat_commands=ChatCommandsConfig(
            allow="any", bot_display_name="Протоколист (запись)"
        ),
        control_sender=lambda data: controls.append(data) or 1,
        chat_source="mock",
    )
    assert pipe.mode_in_name is True
    pipe.pause_recording()
    assert pipe.recording_state == "paused"
    actions = []
    for raw in controls:
        msg_type, payload = decode_message(raw)
        if msg_type == "control":
            action, rest = decode_control_payload(payload)
            actions.append((action, rest))
    rename = [a for a in actions if a[0] == CONTROL_SET_DISPLAY_NAME]
    assert rename, actions
    assert rename[-1][1]["name"].startswith(PREFIX_PAUSED)
    assert "Протоколист" in rename[-1][1]["name"]
    events = (tmp_path / "mode-name" / "events.jsonl").read_text(encoding="utf-8")
    assert '"phase": "request"' in events
    assert "display_name" in events


def test_pipeline_prefixes_chat_on_pause(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("JAZZ_SCRIBE_MODE_IN_NAME", "1")
    controls: list[bytes] = []
    store = MeetingStore(tmp_path, "mode-chat")
    pipe = MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy")),
        window_seconds=0.5,
        chat_commands=ChatCommandsConfig(
            allow="any", bot_display_name="Протоколист (запись)"
        ),
        control_sender=lambda data: controls.append(data) or 1,
        chat_source="mock",
    )
    pipe.pause_recording()
    controls.clear()
    pipe._deliver_bot_text("запись на паузе", in_reply_to="status")
    chat_sends = []
    for raw in controls:
        msg_type, payload = decode_message(raw)
        if msg_type == "control":
            action, rest = decode_control_payload(payload)
            if action == CONTROL_CHAT_SEND:
                chat_sends.append(rest.get("text", ""))
    assert chat_sends, controls
    assert chat_sends[-1].startswith(PREFIX_PAUSED)
