"""Local coverage for scripts/ci_pr_logic_gate_smoke.py (synthetic O4)."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "ci_pr_logic_gate_smoke.py"


def _load():
    spec = importlib.util.spec_from_file_location("ci_pr_logic_gate_smoke", _SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_ci_pr_logic_gate_smoke_pass(tmp_path: Path) -> None:
    mod = _load()
    assert mod.run_smoke(tmp_path / "work") == 0


def test_ci_pr_logic_gate_smoke_cli(tmp_path: Path) -> None:
    work = tmp_path / "cli-work"
    proc = subprocess.run(
        [sys.executable, str(_SCRIPT), "--work-dir", str(work)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "NEGATIVE OK" in proc.stdout
    assert "ci_pr_logic_gate_smoke PASS" in proc.stdout
    assert all(ord(ch) < 128 for ch in proc.stdout)
