"""Performance budgets: CLI cold start, lazy heavy imports, offline sockets."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src"

# CI runners can be slower; keep a hard budget either way.
_HELP_BUDGET_S = 2.5 if os.environ.get("CI") else 1.0


def test_cold_help_under_budget() -> None:
    """``python -m jazz_scribe --help`` cold start must stay snappy."""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
    # Windows consoles default to cp1252; help contains RU / arrows — force UTF-8 I/O.
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    # Fresh interpreter — no warm caches from this process.
    t0 = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, "-m", "jazz_scribe", "--help"],
        cwd=str(REPO),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    elapsed = time.perf_counter() - t0
    assert proc.returncode == 0, proc.stderr or proc.stdout
    out = proc.stdout or ""
    err = proc.stderr or ""
    blob = f"{out}\n{err}".lower()
    assert "simulate" in blob or "usage" in blob or "glossary" in blob
    assert elapsed < _HELP_BUDGET_S, f"--help took {elapsed:.3f}s (budget {_HELP_BUDGET_S}s)"


def test_import_jazz_scribe_without_heavy_asr_stack() -> None:
    """Top-level import must not pull torch / faster_whisper / gigaam."""
    code = r"""
import sys
import jazz_scribe
assert jazz_scribe.__version__
heavy = [m for m in ("torch", "faster_whisper", "gigaam", "ctranslate2") if m in sys.modules]
print("OK", jazz_scribe.__version__, "heavy=", heavy)
raise SystemExit(0 if not heavy else 2)
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(REPO),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "heavy= []" in (proc.stdout or "")


def test_cli_module_import_keeps_whisper_lazy() -> None:
    code = r"""
import sys
import jazz_scribe.cli  # noqa: F401
heavy = [m for m in ("torch", "faster_whisper", "gigaam") if m in sys.modules]
print("OK heavy=", heavy)
raise SystemExit(0 if not heavy else 2)
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(REPO),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")


def test_simulate_mock_offline_with_sockets_banned(tmp_path: Path, ban_network) -> None:
    """Mock simulate must not open AF_INET sockets (no cloud)."""
    from jazz_scribe.cli import main

    rc = main(
        [
            "simulate",
            "--meetings-root",
            str(tmp_path / "m"),
            "--meeting-id",
            "offline-sim",
            "--asr",
            "mock",
            "--protocol",
            "none",
        ]
    )
    assert rc == 0
    assert (tmp_path / "m" / "offline-sim" / "transcript.md").is_file()


def test_protocol_none_offline_with_sockets_banned(tmp_path: Path, ban_network) -> None:
    from jazz_scribe.cli import main
    from jazz_scribe.meeting_store import MeetingStore
    from jazz_scribe.types import MeetingEvent

    store = MeetingStore(tmp_path / "m", "p1")
    store.append_event(MeetingEvent(ts="t0", type="meeting_started", detail={}))
    store.transcript_md_path.write_text("Алиса: привет\n", encoding="utf-8")
    rc = main(
        [
            "protocol",
            "--meetings-root",
            str(tmp_path / "m"),
            "--meeting-id",
            "p1",
            "--provider",
            "none",
        ]
    )
    assert rc == 0
    assert store.protocol_md_path.is_file()
