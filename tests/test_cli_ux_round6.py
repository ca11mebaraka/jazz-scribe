"""CLI UX: did-you-mean, completion, exit codes, missing-tool RU hints."""

from __future__ import annotations

from jazz_scribe.cli import main
from jazz_scribe.cli_suggest import suggest_commands
from jazz_scribe.errors_ru import (
    EXIT_OK,
    EXIT_USAGE,
    missing_asr_model,
    missing_ffmpeg,
    missing_microphone,
    missing_write_permission,
)


def test_suggest_commands_typo() -> None:
    assert "simulate" in suggest_commands("simulte")
    assert "doctor" in suggest_commands("docter")
    assert suggest_commands("zzzz-nope") == []
    assert suggest_commands("join")[0] == "live"


def test_cli_unknown_command_did_you_mean(capsys) -> None:
    rc = main(["simulte"])
    assert rc == EXIT_USAGE
    err = capsys.readouterr().err
    assert "cli_unknown_cmd" in err or "Неизвестная команда" in err
    assert "simulate" in err.lower() or "имели в виду" in err


def test_cli_unknown_join_points_to_live(capsys) -> None:
    rc = main(["join"])
    assert rc == EXIT_USAGE
    err = capsys.readouterr().err
    assert "live" in err.lower()
    assert "join" in err.lower()


def test_cli_unknown_update_points_to_script(capsys) -> None:
    rc = main(["update"])
    assert rc == EXIT_USAGE
    err = capsys.readouterr().err
    assert "update-jazz-scribe" in err.lower() or "fetch-models" in err.lower()


def test_completion_bash_lists_commands(capsys) -> None:
    assert main(["completion", "bash"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "complete -F" in out
    assert "doctor" in out
    assert "simulate" in out


def test_completion_zsh(capsys) -> None:
    assert main(["completion", "zsh"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "#compdef" in out
    assert "doctor" in out


def test_missing_tool_ru_hints() -> None:
    assert "ffmpeg" in missing_ffmpeg().message.lower()
    assert "PATH" in missing_ffmpeg().hint or "path" in missing_ffmpeg().hint.lower()
    m = missing_asr_model(profile="balanced", models_dir="models")
    assert "balanced" in m.message
    assert "fetch-models" in m.hint
    assert "микрофон" in missing_microphone().message.lower()
    assert "--mock" in missing_microphone().hint
    w = missing_write_permission(r"C:\Program Files\x")
    assert "Program Files" in w.message or "прав" in w.message.lower()
    assert "doctor" in w.hint
