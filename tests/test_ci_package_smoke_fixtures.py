"""Regressions for the CI package smoke: synthetic fixtures must not poison dist/.

Two defects shipped in the PR that added the package smoke on PRs:

1. `scripts/ci_pr_package_logic_smoke.ps1` wrote its synthetic full-zip into
   `dist/` as `jazz-scribe-<ver>-win-x64.zip`. That stub has a 4-byte
   `runtime/python/python.exe`, so the following "Verify packaged zip self-check"
   step could extract it and die with
   "The specified executable is not a valid application for this OS platform".
   It stayed hidden only while the stub version happened to equal the version
   being built (the real build then overwrote it). The first version bump after
   that PR exposed it.

2. `scripts/package-windows.ps1` in `PackageKind=logic` fell back to the FIRST
   `jazz-scribe-*-win-x64.zip` in dist/, regardless of version. Combined with (1)
   it could compute the logic-package fingerprint from a foreign synthetic zip.

These tests are static guards: they read the scripts as text, so they run fast on
every platform and cannot be skipped by a missing PowerShell host.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SMOKE = REPO / "scripts" / "ci_pr_package_logic_smoke.ps1"
PACKAGER = REPO / "scripts" / "package-windows.ps1"
CI = REPO / ".github" / "workflows" / "ci.yml"


def _read(path: Path) -> str:
    assert path.is_file(), f"expected {path} to exist"
    return path.read_text(encoding="utf-8", errors="replace")


@pytest.mark.parametrize("script", [SMOKE, PACKAGER], ids=["ci-smoke", "packager"])
def test_ps1_scripts_exist(script: Path) -> None:
    assert script.is_file()


def test_synthetic_zip_is_not_written_into_dist() -> None:
    """The synthetic stub zip must live under its isolated work dir, never dist/."""
    text = _read(SMOKE)
    # Locate the line that builds $fullZip and assert it derives from $WorkDir.
    match = re.search(r"^\s*\$fullZip\s*=\s*(.+)$", text, re.MULTILINE)
    assert match, "expected a $fullZip assignment in the smoke script"
    assignment = match.group(1)
    assert "$WorkDir" in assignment, (
        "synthetic full zip must be written under $WorkDir; writing it into dist/ "
        f"lets the zip-smoke step extract a stub build. Found: {assignment!r}"
    )
    assert "dist" not in assignment.lower(), (
        f"synthetic full zip must not go into dist/. Found: {assignment!r}"
    )


def test_synthetic_zip_name_is_not_a_real_release_name() -> None:
    """The stub must not be named like a shippable artifact."""
    text = _read(SMOKE)
    match = re.search(r"^\s*\$fullZip\s*=\s*(.+)$", text, re.MULTILINE)
    assert match
    assignment = match.group(1)
    # A real artifact is "jazz-scribe-<ver>-win-x64.zip"; anything globbing as one
    # can be picked up by Get-ChildItem dist/jazz-scribe-*-win-x64.zip.
    assert not re.search(r'jazz-scribe-\$?[\w.]+-win-x64\.zip', assignment), (
        "synthetic zip must not use the real artifact naming pattern; "
        f"found {assignment!r}"
    )


def test_packager_logic_fallback_is_version_pinned() -> None:
    """PackageKind=logic must only reuse a full zip of the SAME version."""
    text = _read(PACKAGER)
    # Find the logic branch's dist fallback glob.
    branch = text.split("elseif ($buildLogic)", 1)
    assert len(branch) == 2, "expected an 'elseif ($buildLogic)' branch in the packager"
    tail = branch[1][:4000]
    globs = re.findall(r'Get-ChildItem[^\n]*-Filter\s+"([^"]+)"', tail)
    assert globs, "expected a Get-ChildItem -Filter fallback in the logic branch"
    for pattern in globs:
        assert "$Version" in pattern, (
            "logic fingerprint fallback must pin the version in the -Filter glob, "
            f"otherwise a foreign/stale zip is used. Found pattern {pattern!r}"
        )
        assert pattern != "jazz-scribe-*-win-x64.zip", (
            "wildcard-version glob reintroduces the cross-version fingerprint bug"
        )


def test_ci_smoke_resolves_zip_by_exact_version() -> None:
    """The zip smoke step must resolve the artifact by exact version + size floor."""
    text = _read(CI)
    step = text.split("Verify packaged zip self-check", 1)
    assert len(step) == 2, "expected a 'Verify packaged zip self-check' step in ci.yml"
    body = step[1][:3000]
    assert "Get-ChildItem dist/jazz-scribe-*-win-x64.zip" not in body, (
        "resolving the zip with a version wildcard can select a stale/synthetic "
        "artifact; pin it to the version from pyproject.toml"
    )
    assert "pyproject.toml" in body, (
        "the smoke step should read the version from pyproject.toml to build the "
        "expected artifact name"
    )
    assert re.search(r"\$zip\.Length\s*-lt\s*\d+MB", body), (
        "the smoke step should reject suspiciously small zips so a stub build "
        "fails clearly instead of 'not a valid application'"
    )


def test_packager_asserts_utf8_bom_for_packaged_ps1() -> None:
    """Package smoke surface: non-ASCII .ps1 copied into OutDir must get a BOM check."""
    text = _read(PACKAGER)
    assert "function Assert-Ps1Utf8BomIfNonAscii" in text
    assert "Assert-PackagedScriptsEncoding -LayoutRoot $OutDir" in text
    assert "UTF-8 BOM required for non-ASCII PowerShell script" in text
