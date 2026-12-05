"""Upgrade path: v0.1.19 / v0.1.21 workdirs open on current main without loss.

Covers meeting sessions, settings precedence (old TOML), glossary files, and
legacy CLI flags that must remain additive-compatible.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from jazz_scribe.cli import main
from jazz_scribe.errors_ru import EXIT_OK
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.settings import log_level, resolve_bool, resolve_str

FIXTURES = Path(__file__).resolve().parent / "fixtures"
FX_019 = FIXTURES / "upgrade_0_1_19"
FX_021 = FIXTURES / "upgrade_0_1_21"


def _seed_meeting(tmp_path: Path, fx: Path, meeting_id: str) -> Path:
    meeting = tmp_path / "meetings" / meeting_id
    meeting.mkdir(parents=True)
    for name in (
        "run_meta.json",
        "transcript.jsonl",
        "participants.json",
        "events.jsonl",
    ):
        shutil.copy(fx / name, meeting / name)
    (meeting / "transcript.md").write_text(
        "\n".join(
            f"[{json.loads(line)['ts_start']}] {json.loads(line)['participant_name']}: "
            f"{json.loads(line)['text']}"
            for line in (fx / "transcript.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
        + "\n",
        encoding="utf-8",
    )
    return meeting


@pytest.mark.parametrize(
    ("fx", "meeting_id", "version"),
    [
        (FX_019, "legacy-019", "0.1.19"),
        (FX_021, "legacy-021", "0.1.21"),
    ],
)
def test_upgrade_opens_legacy_session_and_protocol(
    tmp_path: Path, fx: Path, meeting_id: str, version: str
) -> None:
    meeting = _seed_meeting(tmp_path, fx, meeting_id)
    store = MeetingStore(tmp_path / "meetings", meeting_id)
    meta = store.read_meta()
    assert meta["app_version"] == version
    segs = store.read_transcript_segments()
    assert len(segs) >= 2
    assert store.read_events()
    people = store.read_participants_raw()
    assert people[0]["name"] == "Алиса"

    # Additive write must keep legacy version unless caller overwrites it.
    merged = dict(meta)
    merged["asr_chunks"] = int(meta.get("asr_chunks") or 0) + 1
    store.write_meta(merged)
    again = store.read_meta()
    assert again["app_version"] == version
    assert again["asr_chunks"] == merged["asr_chunks"]

    rc = main(
        [
            "protocol",
            "--meetings-root",
            str(tmp_path / "meetings"),
            "--meeting-id",
            meeting_id,
            "--provider",
            "none",
        ]
    )
    assert rc == EXIT_OK
    assert (meeting / "protocol.md").is_file()
    assert (meeting / "protocol.md").read_text(encoding="utf-8").strip()
    # Core artifacts still present after protocol rewrite.
    for name in (
        "run_meta.json",
        "transcript.jsonl",
        "transcript.md",
        "participants.json",
        "events.jsonl",
    ):
        assert (meeting / name).is_file()


@pytest.mark.parametrize("fx", [FX_019, FX_021])
def test_upgrade_settings_toml_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fx: Path
) -> None:
    home = tmp_path / "app_home"
    cfg = home / "config"
    cfg.mkdir(parents=True)
    shutil.copy(fx / "jazz-scribe.toml", cfg / "jazz-scribe.toml")
    monkeypatch.delenv("JAZZ_LOG_LEVEL", raising=False)
    monkeypatch.delenv("JAZZ_SCRIBE_CONFIG", raising=False)

    got = log_level(app_home=home, environ={})
    expected = "WARNING" if fx is FX_019 else "INFO"
    assert got.value == expected
    assert got.source == "toml"

    # CLI wins over old toml.
    assert log_level(cli="DEBUG", app_home=home, environ={}).source == "cli"
    # Env wins over old toml.
    assert (
        log_level(app_home=home, environ={"JAZZ_LOG_LEVEL": "ERROR"}).source == "env"
    )

    if fx is FX_021:
        defer = resolve_bool(
            "auto_defer_asr",
            default=False,
            toml_path=("alerts", "auto_defer_asr"),
            app_home=home,
            environ={},
        )
        assert defer.value is True
        assert defer.source == "toml"


@pytest.mark.parametrize("fx", [FX_019, FX_021])
def test_upgrade_glossary_file_and_legacy_aliases(
    tmp_path: Path, fx: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gloss = tmp_path / "asr_glossary.toml"
    shutil.copy(fx / "asr_glossary.toml", gloss)
    # --glossary-file alias (post-0.1.21 additive) must still load 0.1.19 map.
    rc = main(
        [
            "glossary",
            "explain",
            "обсудим",
            "salute",
            "jazz",
            "и",
            "jigga",
            "am",
            "--glossary-file",
            str(gloss),
        ]
    )
    assert rc == EXIT_OK
    out = capsys.readouterr().out
    assert "СалютДжаз" in out or "GigaAM" in out or "hits:" in out

    # --asr-glossary-file (0.1.19-era flag) still works.
    rc2 = main(
        [
            "glossary",
            "explain",
            "faster",
            "whisper",
            "--asr-glossary-file",
            str(gloss),
            "--format",
            "json",
        ]
    )
    assert rc2 == EXIT_OK
    blob = capsys.readouterr().out
    assert "faster-whisper" in blob or "hits" in blob


def test_upgrade_env_glossary_file_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gloss = tmp_path / "from-env.toml"
    shutil.copy(FX_019 / "asr_glossary.toml", gloss)
    monkeypatch.setenv("JAZZ_GLOSSARY_FILE", str(gloss))
    # resolve via settings-style env (document key presence for operators).
    got = resolve_str(
        "glossary_file",
        default="",
        env_key="JAZZ_GLOSSARY_FILE",
        environ={"JAZZ_GLOSSARY_FILE": str(gloss)},
    )
    assert got.source == "env"
    assert Path(got.value) == gloss


def test_simulate_help_keeps_legacy_flags(capsys: pytest.CaptureFixture[str]) -> None:
    """Old flags from 0.1.19/0.1.21 must remain in simulate --help (additive only)."""
    rc = main(["simulate", "--help"])
    assert rc == EXIT_OK
    text = capsys.readouterr().out
    for flag in (
        "--asr-glossary",
        "--asr-glossary-file",
        "--no-asr-polish",
        "--asr-language",
        "--glossary-file",
    ):
        assert flag in text, f"missing legacy/compat flag {flag}"
