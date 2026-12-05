"""Tests for scripts/scan-secrets.py."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCAN = REPO / "scripts" / "scan-secrets.py"


def test_scan_secrets_script_exists() -> None:
    assert SCAN.is_file()


def test_scan_secrets_clean_on_repo() -> None:
    proc = subprocess.run(
        [sys.executable, str(SCAN), "--fail"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "clean" in proc.stdout.lower()


def test_scan_secrets_rules_cover_jazz_key() -> None:
    text = SCAN.read_text(encoding="utf-8")
    assert "jazz-sdk-key-assignment" in text
    assert "room-password-assignment" in text
    # Mirror the production pattern for a quick sanity check.
    pat = re.compile(r"(?i)\bJAZZ_SDK_KEY\s*=\s*['\"]?[A-Za-z0-9_\-]{16,}")
    assert pat.search('JAZZ_SDK_KEY="abcdefghijklmnopqrstuvwxyz12"')
    assert not pat.search("JAZZ_SDK_KEY=")
