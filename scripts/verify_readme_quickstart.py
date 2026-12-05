#!/usr/bin/env python3
"""Clean-room check: README quickstart / dev commands in an empty venv (mock ASR).

Fails if documented commands drift from what actually runs, or if the smoke
path breaks. Intended for Linux/macOS CI and local night QA — Windows portable
zip steps are asserted as present in README, then mapped to ``python -m jazz_scribe``.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
README = REPO / "README.md"

# Commands that must appear in README (portable quickstart + source/dev).
REQUIRED_README_SNIPPETS = (
    "jazz-scribe.cmd --self-check",
    "jazz-scribe.cmd --fetch-models --profile balanced",
    "jazz-scribe.cmd simulate --asr mock",
    'python -m pip install -e ".[dev]"',
    "python -m pytest -q",
)

# Dev equivalents executed in clean venv (mock engine, no secrets/models).
DEV_SMOKE_STEPS: tuple[tuple[str, list[str]], ...] = (
    ("self-check", ["-m", "jazz_scribe", "self-check"]),
    (
        "simulate mock",
        ["-m", "jazz_scribe", "simulate", "--asr", "mock", "--meeting-id", "qs-mock"],
    ),
    ("help", ["-m", "jazz_scribe", "--help"]),
)


def _fail(msg: str) -> None:
    print(f"verify_readme_quickstart: FAIL: {msg}", file=sys.stderr, flush=True)
    raise SystemExit(1)


def check_readme_snippets() -> None:
    text = README.read_text(encoding="utf-8")
    for snip in REQUIRED_README_SNIPPETS:
        if snip not in text:
            _fail(f"README missing documented snippet: {snip!r}")
    # Portable quickstart section heading
    if "Быстрый старт" not in text:
        _fail("README missing «Быстрый старт» section")
    print("README snippets: OK", flush=True)


def _run(cmd: list[str], *, cwd: Path, env: dict[str, str]) -> None:
    print("+", " ".join(cmd), flush=True)
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout or "")
        sys.stderr.write(proc.stderr or "")
        _fail(f"command failed ({proc.returncode}): {' '.join(cmd)}")
    # Surface a short tail for CI logs
    tail = (proc.stdout or "").strip().splitlines()[-5:]
    for line in tail:
        print(line, flush=True)


def run_clean_venv_smoke(*, keep: bool = False) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="jazz-scribe-qs-"))
    try:
        venv_dir = tmp / "venv"
        print(f"Creating venv at {venv_dir}", flush=True)
        venv.EnvBuilder(with_pip=True).create(venv_dir)
        if os.name == "nt":
            py = venv_dir / "Scripts" / "python.exe"
            pip = [str(py), "-m", "pip"]
        else:
            py = venv_dir / "bin" / "python"
            pip = [str(py), "-m", "pip"]
        env = os.environ.copy()
        env["VIRTUAL_ENV"] = str(venv_dir)
        env["PATH"] = str(py.parent) + os.pathsep + env.get("PATH", "")
        # Avoid picking up a dirty editable install from outside
        env.pop("PYTHONPATH", None)
        work = tmp / "work"
        work.mkdir()
        # Light install path matching README «Разработка»
        _run([*pip, "install", "-U", "pip"], cwd=REPO, env=env)
        _run([*pip, "install", "-e", ".[dev]"], cwd=REPO, env=env)
        for label, args in DEV_SMOKE_STEPS:
            print(f"==> {label}", flush=True)
            _run([str(py), *args], cwd=work, env=env)
        # Meeting artifacts from simulate must appear under work/meetings
        meetings = work / "meetings"
        if not meetings.is_dir() or not any(meetings.iterdir()):
            _fail("simulate --asr mock did not create meetings/ artifacts")
        print("clean-room quickstart smoke: OK", flush=True)
    finally:
        if keep:
            print(f"Kept temp dir: {tmp}", flush=True)
        else:
            shutil.rmtree(tmp, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--snippets-only",
        action="store_true",
        help="Only assert README contains required command snippets",
    )
    parser.add_argument(
        "--keep-tmpdir",
        action="store_true",
        help="Do not delete the clean-room temp directory",
    )
    args = parser.parse_args(argv)
    check_readme_snippets()
    if args.snippets_only:
        return 0
    # Under CI matrix we already run full pytest; allow light mode via env.
    if os.environ.get("JAZZ_QUICKSTART_SNIPPETS_ONLY", "").strip() in {"1", "true", "yes"}:
        print("JAZZ_QUICKSTART_SNIPPETS_ONLY set — skipping venv smoke", flush=True)
        return 0
    run_clean_venv_smoke(keep=bool(args.keep_tmpdir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
