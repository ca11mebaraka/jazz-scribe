"""CLI selftest offline path (no ASR models / no secrets)."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.cli import main


def test_selftest_offline_perfect_hyp(tmp_path: Path, capsys) -> None:
    out = tmp_path / "st-out"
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
    assert rc == 0
    assert (out / "selftest-report.json").is_file()
    printed = capsys.readouterr().out
    assert "pass=" in printed
    assert "wer=" in printed


def test_self_check_cli(tmp_path: Path, capsys) -> None:
    # Minimal app-home layout: self-check should still return 0 or 1 without crash
    home = tmp_path / "app"
    home.mkdir()
    rc = main(["self-check", "--app-home", str(home)])
    assert rc in {0, 1}
    assert capsys.readouterr().out.strip()


def test_meetings_purge_dry_run(tmp_path: Path, capsys) -> None:
    root = tmp_path / "meetings"
    (root / "old").mkdir(parents=True)
    rc = main(
        [
            "meetings",
            "purge",
            "--meetings-root",
            str(root),
            "--meeting-id",
            "old",
            "--dry-run",
        ]
    )
    assert rc == 0
    assert (root / "old").is_dir()
    assert "Would remove" in capsys.readouterr().out
