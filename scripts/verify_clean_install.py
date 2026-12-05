#!/usr/bin/env python3
"""Cross-platform clean venv install check (CI / night QA)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="jazz-scribe-clean-"))
    try:
        venv = tmp / "venv"
        subprocess.check_call([sys.executable, "-m", "venv", str(venv)])
        if os.name == "nt":
            py = venv / "Scripts" / "python.exe"
            pip = [str(py), "-m", "pip"]
        else:
            py = venv / "bin" / "python"
            pip = [str(py), "-m", "pip"]
        subprocess.check_call([*pip, "install", "-U", "pip"])
        subprocess.check_call([*pip, "install", "-r", str(ROOT / "requirements" / "ci.txt")])
        subprocess.check_call([*pip, "install", "-e", f"{ROOT}[dev]"])
        subprocess.check_call([str(py), "-m", "ruff", "check", "src", "tests"], cwd=ROOT)
        # Full pytest already runs in the CI Test job; keep clean-install light there.
        run_pytest = os.environ.get("JAZZ_CLEAN_INSTALL_PYTEST", "").lower() in {
            "1",
            "true",
            "yes",
        } or not os.environ.get("CI")
        if run_pytest:
            subprocess.check_call([str(py), "-m", "pytest", "-q"], cwd=ROOT)
            subprocess.check_call(
                [str(py), "scripts/scan-secrets.py", "--fail"],
                cwd=ROOT,
            )
        out = subprocess.check_output(
            [
                str(py),
                "-c",
                "import jazz_scribe, jazz_scribe.cli, jazz_scribe.asr; "
                "print(jazz_scribe.__version__)",
            ],
            cwd=ROOT,
            text=True,
        )
        print("jazz_scribe", out.strip())
        print("verify_clean_install: OK")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
