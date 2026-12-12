#!/usr/bin/env python3
"""Smoke: a packaged (or source) jazz-scribe must expose the acceptance-critical surface.

Guards against shipping a portable zip that lags tip ``main`` (acceptance issues
#229 / #230: v0.1.33 zip lacked ``llm`` (#215) and ``/scribe start|note|stop`` (#223)).

Checks (all hard):
  1. top-level ``--help`` lists the ``llm`` command;
  2. ``llm -h`` lists ``ollama-install|ollama-serve|ollama-stop|ollama-status|pull``;
  3. ``llm ollama-status --app-home <tmp>`` prints a status block and no Traceback
     (exit 0 = running, 1 = not running; both are fine);
  4. ``/scribe`` parser knows ``start``, ``note``, ``stop`` (+ ``stop confirm``),
     the unknown-command reply advertises them, and ``manual_notes`` is importable
     and round-trips a note to ``manual_notes.jsonl``.

No network, no secrets, no Ollama download. Safe on Windows zip, Linux CI and
source checkouts.

Usage:
  # packaged zip (extracted):
  python scripts/verify_packaged_cli_surface.py \
      --launcher <extract>\\jazz-scribe.cmd --python <extract>\\runtime\\python\\python.exe
  # source tree (PYTHONPATH=src):
  python scripts/verify_packaged_cli_surface.py
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REQUIRED_TOP_LEVEL = ("llm",)
REQUIRED_LLM_SUBCOMMANDS = (
    "ollama-install",
    "ollama-serve",
    "ollama-stop",
    "ollama-status",
    "pull",
)
REQUIRED_SCRIBE_COMMANDS = ("start", "note", "stop")

# Executed with the packaged interpreter so it exercises the *shipped* jazz_scribe.
_SCRIBE_PROBE = r"""
import json, sys, tempfile
from pathlib import Path
from typing import get_args

from jazz_scribe import manual_notes, scribe_commands as sc

out = {"command_names": sorted(get_args(sc.CommandName))}
cases = {
    "start": sc.parse_scribe_command("/scribe start"),
    "note": sc.parse_scribe_command("/scribe note smoke note"),
    "stop": sc.parse_scribe_command("/scribe stop"),
    "stop_confirm": sc.parse_scribe_command("/scribe stop confirm"),
}
out["parsed"] = {k: (v.command if v else None) for k, v in cases.items()}
out["note_args"] = cases["note"].args if cases["note"] else None
out["reply_unknown"] = sc.REPLY_UNKNOWN
with tempfile.TemporaryDirectory() as td:
    path = Path(td) / "manual_notes.jsonl"
    rec = manual_notes.note_record(
        ts="2026-01-01T00:00:00Z", author="smoke", author_id=None, text="smoke note"
    )
    manual_notes.append_manual_note(path, rec)
    out["notes_roundtrip"] = len(manual_notes.read_manual_notes(path))
print(json.dumps(out, ensure_ascii=True))
"""


def _run(cmd: list[str], *, env: dict[str, str], timeout: float = 120.0) -> tuple[int, str]:
    proc = subprocess.run(
        cmd,
        capture_output=True,
        env=env,
        timeout=timeout,
        stdin=subprocess.DEVNULL,
    )
    text = (proc.stdout or b"").decode("utf-8", "replace") + (proc.stderr or b"").decode(
        "utf-8", "replace"
    )
    return proc.returncode, text


def check_surface(*, python: Path | str, launcher: Path | None = None) -> list[str]:
    """Return a list of failure strings (empty = pass)."""
    errors: list[str] = []
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env.setdefault("JAZZ_SKIP_PREFLIGHT", "1")
    base = [str(launcher)] if launcher else [str(python), "-m", "jazz_scribe"]

    # 1. top-level help
    code, out = _run([*base, "--help"], env=env)
    if code != 0:
        errors.append(f"--help exit={code}")
    for name in REQUIRED_TOP_LEVEL:
        if name not in out:
            errors.append(f"--help does not list command {name!r}")

    # 2. llm -h
    code, out = _run([*base, "llm", "-h"], env=env)
    if code != 0:
        errors.append(f"llm -h exit={code}: {out.strip()[:200]}")
    if "cli_unknown_cmd" in out:
        errors.append("llm -h -> cli_unknown_cmd (CLI lacks #215 llm surface)")
    for sub in REQUIRED_LLM_SUBCOMMANDS:
        if sub not in out:
            errors.append(f"llm -h does not list subcommand {sub!r}")

    # 3. llm ollama-status without traceback (never installs / downloads anything)
    with tempfile.TemporaryDirectory() as td:
        code, out = _run([*base, "llm", "ollama-status", "--app-home", td], env=env)
    if "Traceback" in out:
        errors.append("llm ollama-status printed a Traceback")
    if code not in (0, 1):
        errors.append(f"llm ollama-status exit={code} (expected 0 or 1)")
    if "base_url=" not in out:
        errors.append("llm ollama-status did not print a status block (base_url=)")

    # 4. /scribe start|note|stop + manual_notes, using the shipped interpreter
    code, out = _run([str(python), "-c", _SCRIBE_PROBE], env=env)
    if code != 0:
        errors.append(f"scribe probe failed exit={code}: {out.strip()[-300:]}")
        return errors
    try:
        data = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        errors.append(f"scribe probe returned non-JSON: {out.strip()[-200:]}")
        return errors
    for name in REQUIRED_SCRIBE_COMMANDS:
        if name not in data.get("command_names", []):
            errors.append(f"CommandName lacks {name!r}: {data.get('command_names')}")
        if name not in data.get("reply_unknown", ""):
            errors.append(f"unknown-command reply does not advertise {name!r}")
    parsed = data.get("parsed", {})
    for key, expect in (
        ("start", "start"),
        ("note", "note"),
        ("stop", "stop"),
        ("stop_confirm", "stop_confirm"),
    ):
        if parsed.get(key) != expect:
            errors.append(f"/scribe {key.replace('_', ' ')} parsed as {parsed.get(key)!r}")
    if data.get("note_args") != ["smoke note"]:
        errors.append(f"/scribe note args={data.get('note_args')!r}")
    if data.get("notes_roundtrip") != 1:
        errors.append("manual_notes.jsonl round-trip failed")
    return errors


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--launcher", type=Path, default=None, help="jazz-scribe.cmd of extracted zip")
    p.add_argument(
        "--python",
        default=sys.executable,
        help="interpreter that has jazz_scribe (default: current; zip: runtime\\python\\python.exe)",
    )
    args = p.parse_args(argv)
    errors = check_surface(python=args.python, launcher=args.launcher)
    if errors:
        print("FAIL packaged CLI surface:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(
        "OK packaged CLI surface: llm "
        + "|".join(REQUIRED_LLM_SUBCOMMANDS)
        + "; /scribe "
        + "|".join(REQUIRED_SCRIBE_COMMANDS)
        + "; manual_notes"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
