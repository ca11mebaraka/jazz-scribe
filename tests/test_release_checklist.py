"""Tests for release checklist / portable zip helpers."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def test_release_checklist_passes_locally() -> None:
    proc = subprocess.run(
        [
            sys.executable,
            str(REPO / "scripts" / "release_checklist.py"),
            "--skip-network",
            "--json",
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    data = json.loads(proc.stdout)
    assert data["ok"] is True
    # Compare against the package itself, not a literal: bumping the version
    # should not require editing this test.
    from jazz_scribe import __version__ as pkg_version
    assert data["package_version"] == pkg_version
    assert data.get("candidate") in (None, "")


def test_docs_version_refs_covers_user_facing_docs() -> None:
    """Гейт docs-version-refs требует текущую версию в user-facing доках.

    Исторические CHANGELOG / release-notes / ADR / verification не входят в список —
    там старые номера допустимы.
    """
    sys.path.insert(0, str(REPO / "scripts"))
    from release_checklist import DOCS_VERSION_REF_PATHS, check_docs_version_refs, package_version

    required = set(DOCS_VERSION_REF_PATHS)
    assert "docs/cli-reference-ru.md" in required
    assert "docs/runbook/user-guide-ru.md" in required
    assert "docs/README.md" in required
    assert "packaging/README.txt" in required
    # Исторические пути не гейтим как «должны содержать текущую версию».
    for hist in (
        "CHANGELOG.md",
        "docs/release-notes",
        "docs/adr",
        "docs/verification",
    ):
        assert not any(p == hist or p.startswith(hist + "/") for p in required)

    ver = package_version()
    result = check_docs_version_refs(ver)
    assert result.id == "docs-version-refs"
    assert result.ok, result.detail

    proc = subprocess.run(
        [
            sys.executable,
            str(REPO / "scripts" / "release_checklist.py"),
            "docs-version-refs",
            "--skip-network",
            "--json",
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    data = json.loads(proc.stdout)
    assert data["ok"] is True
    assert len(data["checks"]) == 1
    assert data["checks"][0]["id"] == "docs-version-refs"
    assert data["checks"][0]["ok"] is True


def test_jev_acceptance_gate_listed_on_skip_network() -> None:
    """Checklist must surface the mandatory Jev acceptance item even offline."""
    proc = subprocess.run(
        [
            sys.executable,
            str(REPO / "scripts" / "release_checklist.py"),
            "--skip-network",
            "--json",
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    data = json.loads(proc.stdout)
    assert data["ok"] is True
    ids = [c["id"] for c in data["checks"]]
    assert "jev-acceptance-gate" in ids
    gate = next(c for c in data["checks"] if c["id"] == "jev-acceptance-gate")
    assert gate["ok"] is True
    assert gate.get("soft") is True
    assert "release PR" in gate["detail"]


def test_jev_acceptance_gate_hard_fail_on_red_run(monkeypatch) -> None:
    sys.path.insert(0, str(REPO / "scripts"))
    import release_checklist as rc

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            payload = {
                "workflow_runs": [
                    {
                        "id": 99,
                        "status": "completed",
                        "conclusion": "failure",
                        "head_sha": "abc123def456",
                    }
                ]
            }
            return json.dumps(payload).encode("utf-8")

    monkeypatch.setattr(rc.urllib.request, "urlopen", lambda *a, **k: _Resp())
    result = rc.check_jev_acceptance_gate(head_sha="abc123def456")
    assert result.id == "jev-acceptance-gate"
    assert result.ok is False
    assert result.soft is False
    assert "failure" in result.detail


def test_doctor_alias_runs_self_check() -> None:
    # Full ``doctor`` extends self-check; pin offline + low disk floor for CI stability.
    env = os.environ.copy()
    # Isolate from other tests that may leave a tmp JAZZ_SCRIBE_HOME in os.environ.
    env.pop("JAZZ_SCRIBE_HOME", None)
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "jazz_scribe",
            "doctor",
            "--no-network",
            "--min-free-mb",
            "0.001",
        ],
        cwd=REPO,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    out = proc.stdout.lower()
    assert "self_check" in out or "self-check" in out or "pass" in out


def test_portable_manifest_and_compare(tmp_path: Path) -> None:
    # Tiny synthetic zip
    import zipfile

    zpath = tmp_path / "sample.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("VERSION", "0.1.21")
        zf.writestr("jazz-scribe.cmd", "@echo off\n")
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    man = str(REPO / "scripts" / "portable_manifest.py")
    subprocess.run(
        [sys.executable, man, str(zpath), "--out", str(a / "manifest.json")],
        check=True,
        cwd=REPO,
    )
    subprocess.run(
        [sys.executable, man, str(zpath), "--out", str(b / "manifest.json")],
        check=True,
        cwd=REPO,
    )
    (a / "pip-freeze.txt").write_text("torch==2.5.1\n", encoding="utf-8")
    (b / "pip-freeze.txt").write_text("torch==2.5.1\n", encoding="utf-8")
    proc = subprocess.run(
        [
            sys.executable,
            str(REPO / "scripts" / "compare_portable_builds.py"),
            str(a),
            str(b),
            "--out",
            str(tmp_path / "drift.json"),
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
