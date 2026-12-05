"""CLI e2e on Windows-like paths: spaces + Cyrillic (pytest tmp_path).

Exercises doctor, preflight, selftest offline, and glossary under a realistic
user home path such as ``Users\\Иван Петров\\Документы Jazz``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from jazz_scribe.cli import main
from jazz_scribe.errors_ru import EXIT_OK
from tests.helpers_portable_home import make_minimal_app_home


def _win_like_home(tmp_path: Path) -> Path:
    root = tmp_path / "Users" / "Иван Петров" / "Документы Jazz" / "jazz-scribe portable"
    return make_minimal_app_home(root)


def test_doctor_on_cyrillic_space_home(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    home = _win_like_home(tmp_path)
    rc = main(
        [
            "doctor",
            "--app-home",
            str(home),
            "--no-network",
            "--min-free-mb",
            "0.001",
            "--json",
        ]
    )
    assert rc in {0, 1, 2}
    data = json.loads(capsys.readouterr().out)
    assert "checks" in data or "ok" in data or isinstance(data, dict)


def test_preflight_on_cyrillic_space_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    home = _win_like_home(tmp_path)
    bridge = home / "bridge"
    (bridge / "browser").mkdir(parents=True, exist_ok=True)
    (bridge / "package.json").write_text("{}", encoding="utf-8")
    (bridge / "browser" / "join_host.bundle.js").write_text("//", encoding="utf-8")
    (bridge / "node_modules").mkdir(exist_ok=True)
    monkeypatch.setenv("JAZZ_SDK_KEY", "unicode-path-key-xxxx")
    monkeypatch.setenv("JAZZ_ROOM_ID", "room-кириллица")
    monkeypatch.setenv("JAZZ_ROOM_PASSWORD", "secret-pass")
    rc = main(
        [
            "preflight",
            "--app-home",
            str(home),
            "--asr",
            "mock",
            "--no-network",
            "--json",
        ]
    )
    out = capsys.readouterr().out
    data = json.loads(out)
    assert "checks" in data
    assert "secret-pass" not in out
    assert "unicode-path-key" not in out
    assert rc in {0, 1, 2}


def test_selftest_offline_out_dir_unicode(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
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
    assert (out / "selftest-report.json").is_file()
    printed = capsys.readouterr().out
    assert "pass=" in printed
    assert "wer=" in printed


def test_glossary_explain_and_suggest_unicode_paths(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base = tmp_path / "Мои данные" / "глоссарий packs"
    base.mkdir(parents=True)
    gloss = base / "asr glossary.toml"
    gloss.write_text(
        '[glossary]\n"salute jazz" = "СалютДжаз"\n"jigga am" = "GigaAM"\n',
        encoding="utf-8",
    )
    scan = base / "транскрипты"
    scan.mkdir()
    (scan / "встреча 1.txt").write_text(
        "Обсудили salute jazz и jigga am на демо. " * 3,
        encoding="utf-8",
    )

    rc = main(
        [
            "glossary",
            "explain",
            "salute",
            "jazz",
            "--glossary-file",
            str(gloss),
        ]
    )
    assert rc == EXIT_OK
    explained = capsys.readouterr().out
    assert "СалютДжаз" in explained or "hits:" in explained

    rc2 = main(
        [
            "glossary",
            "suggest",
            str(scan),
            "--asr-glossary-file",
            str(gloss),
            "--min-count",
            "2",
            "--format",
            "json",
        ]
    )
    assert rc2 == EXIT_OK
    suggested = capsys.readouterr().out
    # Must not crash on unicode paths; empty suggestions are ok.
    assert isinstance(suggested, str)
