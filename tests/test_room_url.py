"""Room URL resolve / mask / ask — live & selftest --mode live only."""

from __future__ import annotations

import hashlib
import io
import os
from pathlib import Path
import pytest

from jazz_scribe.cli import main
from jazz_scribe.room_url import (
    MSG_USING_CONFIG,
    apply_room_url,
    mask_room_url,
    resolve_and_apply_room_url,
    should_ask_room_url,
)
from jazz_scribe.secret_scrub import scrub_argv, scan_artifacts_for_secrets
from jazz_scribe.session_id import room_slug_from_env


SECRET = "SECRET_TOKEN_ROOM_URL_TEST"
DEFAULT_URL = f"https://salutejazz.ru/calls/abc123?psw={SECRET}"
OTHER_URL = f"https://salutejazz.ru/calls/other99?psw={SECRET}"
MASKED_DEFAULT = "https://salutejazz.ru/calls/abc123?psw=***"


def test_mask_room_url_hides_psw() -> None:
    assert mask_room_url(DEFAULT_URL) == MASKED_DEFAULT
    assert SECRET not in mask_room_url(DEFAULT_URL)
    assert mask_room_url("https://salutejazz.ru/calls/x") == "https://salutejazz.ru/calls/x"
    assert mask_room_url("") == ""
    amp = "https://salutejazz.ru/calls/x?foo=1&psw=tok&bar=2"
    assert mask_room_url(amp) == "https://salutejazz.ru/calls/x?foo=1&psw=***&bar=2"


def test_should_ask_gates() -> None:
    assert should_ask_room_url(stdin_isatty=True) is True
    assert should_ask_room_url(stdin_isatty=False) is False
    assert should_ask_room_url(stdin_isatty=True, mock=True) is False
    assert should_ask_room_url(stdin_isatty=True, no_ask_url=True) is False
    assert should_ask_room_url(stdin_isatty=True, room_url_cli=DEFAULT_URL) is False
    assert should_ask_room_url(stdin_isatty=True, room_url_cli="  ") is True


def test_cli_room_url_overrides_env(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setenv("JAZZ_ROOM_URL", DEFAULT_URL)
    resolved = resolve_and_apply_room_url(
        cli_url=OTHER_URL,
        mock=False,
        no_ask_url=False,
        stdin=io.StringIO(""),
    )
    assert resolved == OTHER_URL
    assert os.environ["JAZZ_ROOM_URL"] == OTHER_URL
    assert room_slug_from_env() == "other99"
    out = capsys.readouterr().out
    assert SECRET not in out
    assert "psw=***" in out
    assert "other99" in out


def test_enter_keeps_config_message(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setenv("JAZZ_ROOM_URL", DEFAULT_URL)
    calls: list[str] = []

    def fake_input(prompt: str) -> str:
        calls.append(prompt)
        return ""

    tty = io.StringIO("")
    tty.isatty = lambda: True  # type: ignore[method-assign]
    resolved = resolve_and_apply_room_url(
        cli_url=None,
        input_fn=fake_input,
        stdin=tty,
    )
    assert resolved == DEFAULT_URL
    assert os.environ["JAZZ_ROOM_URL"] == DEFAULT_URL
    assert len(calls) == 1
    assert MASKED_DEFAULT in calls[0]
    assert SECRET not in calls[0]
    out = capsys.readouterr().out
    assert MSG_USING_CONFIG in out
    assert SECRET not in out


def test_typed_url_applied(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setenv("JAZZ_ROOM_URL", DEFAULT_URL)
    tty = io.StringIO("")
    tty.isatty = lambda: True  # type: ignore[method-assign]
    resolve_and_apply_room_url(
        input_fn=lambda _p: OTHER_URL,
        stdin=tty,
    )
    assert os.environ["JAZZ_ROOM_URL"] == OTHER_URL
    assert room_slug_from_env() == "other99"
    out = capsys.readouterr().out
    assert SECRET not in out
    assert "psw=***" in out


def test_non_tty_no_prompt_no_eof(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JAZZ_ROOM_URL", raising=False)
    # Pipe-like stdin: isatty False; reading would raise if we called input().
    pipe = io.StringIO("")
    assert pipe.isatty() is False

    def boom(_prompt: str) -> str:
        raise EOFError("should not call input on non-TTY")

    resolved = resolve_and_apply_room_url(input_fn=boom, stdin=pipe)
    assert resolved is None
    assert "JAZZ_ROOM_URL" not in os.environ or not os.environ.get("JAZZ_ROOM_URL")


def test_eof_on_tty_uses_config(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setenv("JAZZ_ROOM_URL", DEFAULT_URL)
    tty = io.StringIO("")
    tty.isatty = lambda: True  # type: ignore[method-assign]

    def boom(_prompt: str) -> str:
        raise EOFError

    resolved = resolve_and_apply_room_url(input_fn=boom, stdin=tty)
    assert resolved == DEFAULT_URL
    assert MSG_USING_CONFIG in capsys.readouterr().out


@pytest.mark.parametrize(
    "kwargs",
    [
        {"mock": True},
        {"no_ask_url": True},
        {"cli_url": OTHER_URL},
    ],
)
def test_skip_ask_flags(monkeypatch: pytest.MonkeyPatch, kwargs: dict) -> None:
    monkeypatch.setenv("JAZZ_ROOM_URL", DEFAULT_URL)
    tty = io.StringIO("")
    tty.isatty = lambda: True  # type: ignore[method-assign]

    def boom(_prompt: str) -> str:
        raise AssertionError("prompt must not run")

    resolve_and_apply_room_url(input_fn=boom, stdin=tty, **kwargs)


def test_scrub_argv_masks_room_url_flag() -> None:
    out = scrub_argv(["live", "--room-url", DEFAULT_URL, "--mock"])
    assert out == ["live", "--room-url", "***", "--mock"]
    joined = scrub_argv([f"--room-url={DEFAULT_URL}"])
    assert joined == ["--room-url=***"]
    assert SECRET not in " ".join(out + joined)


def test_env_file_unchanged_after_resolve(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_path = tmp_path / ".env"
    body = f"JAZZ_ROOM_URL={DEFAULT_URL}\nJAZZ_SDK_KEY=dummy\n"
    env_path.write_text(body, encoding="utf-8")
    before = hashlib.sha256(env_path.read_bytes()).hexdigest()
    monkeypatch.setenv("JAZZ_ROOM_URL", DEFAULT_URL)
    tty = io.StringIO("")
    tty.isatty = lambda: True  # type: ignore[method-assign]
    resolve_and_apply_room_url(input_fn=lambda _p: OTHER_URL, stdin=tty)
    after = hashlib.sha256(env_path.read_bytes()).hexdigest()
    assert before == after
    assert env_path.read_text(encoding="utf-8") == body


def test_live_cli_help_and_explain_mask(capsys) -> None:
    code = main(["live", "-h"])
    help_out = capsys.readouterr().out
    assert code == 0
    assert "--room-url" in help_out
    assert "--no-ask-url" in help_out
    assert SECRET not in help_out
    # Help text uses masked psw example, never a raw secret token.
    assert "?psw=***" in help_out or "psw=***" in help_out

    code2 = main(["--lang", "ru", "--explain", "live", "--room-url"])
    expl = capsys.readouterr().out
    assert code2 == 0
    assert "room-url" in expl.lower() or "URL" in expl
    assert SECRET not in expl
    low = expl.lower()
    assert "токен" in low or "psw" in low
    assert "env" in low or ".env" in expl


def test_doctor_self_check_protocol_meetings_no_stdin_ask(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Non-live commands must not call input() for room URL."""
    monkeypatch.setenv("JAZZ_ROOM_URL", DEFAULT_URL)
    monkeypatch.setattr(
        "builtins.input",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("input called")),
    )
    (tmp_path / "runtime").mkdir()
    (tmp_path / "meetings").mkdir()
    main(["doctor", "--app-home", str(tmp_path), "--no-network"])
    main(["self-check", "--app-home", str(tmp_path)])
    main(["protocol", "--meeting-id", "nope", "--app-home", str(tmp_path)])
    main(["meetings", "list", "--app-home", str(tmp_path)])


def test_live_room_url_reaches_session_slug(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    """--room-url applied before allocate_session_id (via run_live path)."""
    from jazz_scribe.asr import AsrConfig
    from jazz_scribe import live as live_mod

    monkeypatch.setenv("JAZZ_ROOM_URL", DEFAULT_URL)
    monkeypatch.setenv("JAZZ_SDK_KEY", "test-key-not-real")
    monkeypatch.setenv("JAZZ_SKIP_PREFLIGHT", "1")
    monkeypatch.delenv("JAZZ_ROOM_ID", raising=False)
    monkeypatch.delenv("JAZZ_CONFERENCE_ID", raising=False)

    seen: dict[str, str] = {}

    def fake_prepare(**kwargs):
        seen["env"] = os.environ.get("JAZZ_ROOM_URL", "")
        seen["slug"] = room_slug_from_env()
        return 0  # early exit after env applied

    monkeypatch.setattr(live_mod, "_prepare_live_session", fake_prepare)
    monkeypatch.setattr(live_mod, "ensure_browser_bundle", lambda *_a, **_k: None)
    monkeypatch.setattr(live_mod, "ensure_chromium", lambda *_a, **_k: None)
    monkeypatch.setattr(live_mod, "_probe_live_writable", lambda *_a, **_k: None)
    monkeypatch.setattr(live_mod, "_ensure_live_asr_deps", lambda *_a, **_k: None)
    monkeypatch.setattr(live_mod, "_load_live_env", lambda *_a, **_k: None)

    code = live_mod.run_live(
        asr_config=AsrConfig(engine="mock", profile="fast"),
        app_home=tmp_path,
        mock=False,
        room_url=OTHER_URL,
        no_ask_url=False,
    )
    assert code == 0
    assert seen["env"] == OTHER_URL
    assert seen["slug"] == "other99"
    out = capsys.readouterr().out
    assert SECRET not in out


def test_live_mock_skips_ask(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from jazz_scribe.asr import AsrConfig
    from jazz_scribe import live as live_mod
    import jazz_scribe.room_url as room_url_mod

    monkeypatch.setenv("JAZZ_SKIP_PREFLIGHT", "1")
    called = {"n": 0}

    def track(**kwargs):
        called["n"] += 1
        assert kwargs.get("mock") is True
        return None

    monkeypatch.setattr(room_url_mod, "resolve_and_apply_room_url", track)
    monkeypatch.setattr(live_mod, "_probe_live_writable", lambda *_a, **_k: None)
    monkeypatch.setattr(live_mod, "_load_live_env", lambda *_a, **_k: None)
    monkeypatch.setattr(live_mod, "_ensure_live_asr_deps", lambda *_a, **_k: None)
    monkeypatch.setattr(live_mod, "_prepare_live_session", lambda **_k: 0)
    code = live_mod.run_live(
        asr_config=AsrConfig(engine="mock", profile="fast"),
        app_home=tmp_path,
        mock=True,
    )
    assert called["n"] == 1
    assert code == 0


def test_apply_room_url_empty_noop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JAZZ_ROOM_URL", raising=False)
    assert apply_room_url("") is None
    assert apply_room_url(None) is None
    assert "JAZZ_ROOM_URL" not in os.environ


def test_meeting_artifacts_do_not_store_room_url_secret(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    """After --room-url with psw=SECRET, meeting files must not contain SECRET."""
    from jazz_scribe.asr import AsrConfig
    from jazz_scribe import live as live_mod
    from jazz_scribe.meeting_store import MeetingStore

    monkeypatch.setenv("JAZZ_ROOM_URL", DEFAULT_URL)
    monkeypatch.setenv("JAZZ_SDK_KEY", "test-key-not-real")
    monkeypatch.setenv("JAZZ_SKIP_PREFLIGHT", "1")
    monkeypatch.delenv("JAZZ_ROOM_ID", raising=False)
    monkeypatch.delenv("JAZZ_CONFERENCE_ID", raising=False)

    meeting_dir = tmp_path / "meetings" / "art-check"

    def fake_prepare(**kwargs):
        # Mimic what live writes without spawning bridge: meta + empty artifacts.
        store = MeetingStore(tmp_path / "meetings", "art-check")
        store.write_meta(
            {
                "source": "live",
                "mock_bridge": True,
                "meeting_id": "art-check",
                "room_slug": room_slug_from_env(),
            }
        )
        (store.path / "events.jsonl").write_text("", encoding="utf-8")
        (store.path / "transcript.md").write_text("# t\n", encoding="utf-8")
        (store.path / "transcript.jsonl").write_text("", encoding="utf-8")
        return 0

    monkeypatch.setattr(live_mod, "_prepare_live_session", fake_prepare)
    monkeypatch.setattr(live_mod, "ensure_browser_bundle", lambda *_a, **_k: None)
    monkeypatch.setattr(live_mod, "ensure_chromium", lambda *_a, **_k: None)
    monkeypatch.setattr(live_mod, "_probe_live_writable", lambda *_a, **_k: None)
    monkeypatch.setattr(live_mod, "_ensure_live_asr_deps", lambda *_a, **_k: None)
    monkeypatch.setattr(live_mod, "_load_live_env", lambda *_a, **_k: None)

    live_mod.run_live(
        asr_config=AsrConfig(engine="mock", profile="fast"),
        app_home=tmp_path,
        mock=False,
        room_url=OTHER_URL,
        meeting_id="art-check",
    )
    out = capsys.readouterr().out
    assert SECRET not in out
    hits = scan_artifacts_for_secrets(tmp_path / "meetings", secrets=[SECRET])
    assert hits == []
    # Folder slug uses room id from URL, never the password token.
    assert SECRET not in str(meeting_dir)
