"""Packaged-CLI surface smoke (acceptance #229 / #230): llm + /scribe start|note|stop."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "verify_packaged_cli_surface",
    _ROOT / "scripts" / "verify_packaged_cli_surface.py",
)
assert _SPEC and _SPEC.loader
_mod = importlib.util.module_from_spec(_SPEC)
sys.modules["verify_packaged_cli_surface"] = _mod
_SPEC.loader.exec_module(_mod)


def test_source_tree_exposes_llm_and_scribe_surface(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTHONPATH", str(_ROOT / "src"))
    errors = _mod.check_surface(python=sys.executable)
    assert errors == []


def test_required_names_match_issue_expectations() -> None:
    assert _mod.REQUIRED_LLM_SUBCOMMANDS == (
        "ollama-install",
        "ollama-serve",
        "ollama-stop",
        "ollama-status",
        "pull",
    )
    assert set(_mod.REQUIRED_SCRIBE_COMMANDS) == {"start", "note", "stop"}


def test_release_and_ci_workflows_run_surface_smoke() -> None:
    for wf in ("release.yml", "ci.yml"):
        text = (_ROOT / ".github" / "workflows" / wf).read_text(encoding="utf-8")
        assert "scripts/verify_packaged_cli_surface.py" in text, wf


def test_launcher_help_banner_lists_llm() -> None:
    """jazz-scribe.cmd --help is a static banner (not argparse): it must advertise llm."""
    text = (_ROOT / "jazz-scribe.cmd").read_text(encoding="utf-8")
    assert "jazz-scribe.cmd llm " in text
    for sub in _mod.REQUIRED_LLM_SUBCOMMANDS:
        assert sub in text