"""Portable ASR ABI gates (numpy / onnxruntime / ctranslate2 / torch)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from helpers_portable_home import make_minimal_app_home

from jazz_scribe.asr_deps import portable_asr_abi_status
from jazz_scribe.self_check import run_self_check


def test_abi_whisper_only_requires_ctranslate2(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        __import__("sys").modules,
        "ctranslate2",
        SimpleNamespace(__version__="4.0.0"),
    )
    ok, checks, fails = portable_asr_abi_status(require_gigaam=False)
    assert ok
    assert any(c.startswith("ctranslate2=") for c in checks)
    assert fails == []


def test_abi_gigaam_rejects_numpy2(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    monkeypatch.setitem(sys.modules, "ctranslate2", SimpleNamespace(__version__="4.0.0"))
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(__version__="2.5.1"))
    monkeypatch.setitem(sys.modules, "onnxruntime", SimpleNamespace(__version__="1.17.3"))
    monkeypatch.setitem(sys.modules, "numpy", SimpleNamespace(__version__="2.1.0"))
    ok, checks, fails = portable_asr_abi_status(require_gigaam=True)
    assert not ok
    assert any("numpy 2.1.0" in f for f in fails)
    assert any(c.startswith("onnxruntime=") for c in checks)


def test_abi_gigaam_accepts_numpy1(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    monkeypatch.setitem(sys.modules, "ctranslate2", SimpleNamespace(__version__="4.0.0"))
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(__version__="2.5.1"))
    monkeypatch.setitem(sys.modules, "onnxruntime", SimpleNamespace(__version__="1.17.3"))
    monkeypatch.setitem(sys.modules, "numpy", SimpleNamespace(__version__="1.26.4"))
    ok, checks, fails = portable_asr_abi_status(require_gigaam=True)
    assert ok, fails
    assert fails == []
    assert any("numpy=1.26.4" in c for c in checks)


def test_self_check_portable_fails_on_numpy2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sys

    home = make_minimal_app_home(tmp_path / "app")
    # Fake portable layout markers so ABI (not node/spike) is the failure under test.
    py = home / "runtime" / "python"
    py.mkdir(parents=True)
    (py / "python.exe").write_text("", encoding="utf-8")
    node = home / "runtime" / "node"
    node.mkdir(parents=True)
    (node / "node.exe").write_text("", encoding="utf-8")
    scripts = home / "bridge" / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / "selftest_audio_spike_host.esm.js").write_text("// stub\n", encoding="utf-8")
    (scripts / "run_selftest_dual_join.mjs").write_text("// stub\n", encoding="utf-8")
    pw = home / "bridge" / "node_modules" / "playwright-core"
    pw.mkdir(parents=True)
    (pw / "cli.js").write_text("// stub\n", encoding="utf-8")

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(__version__="1.0.0"))
    monkeypatch.setitem(sys.modules, "gigaam", SimpleNamespace(__version__="0.1.0"))
    monkeypatch.setitem(sys.modules, "ctranslate2", SimpleNamespace(__version__="4.0.0"))
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(__version__="2.5.1"))
    monkeypatch.setitem(sys.modules, "onnxruntime", SimpleNamespace(__version__="1.17.3"))
    monkeypatch.setitem(sys.modules, "numpy", SimpleNamespace(__version__="2.0.0"))

    result = run_self_check(app_home=home)
    assert not result.ok
    assert any("numpy 2.0.0" in f for f in result.failures)


def test_self_check_long_path_probe_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Probe is win32-only (MAX_PATH); pin platform so Linux/darwin CI still cover it.
    import sys

    monkeypatch.setattr(sys, "platform", "win32")
    home = make_minimal_app_home(tmp_path / "app")
    # Stub portable node so resolve_node_exe does not call shutil.which under win32.
    node = home / "runtime" / "node" / "node.exe"
    node.parent.mkdir(parents=True, exist_ok=True)
    node.write_bytes(b"stub")
    result = run_self_check(app_home=home)
    assert result.ok, result.failures
    joined = "\n".join(result.checks + result.warnings)
    assert "long path" in joined.lower() or "длинн" in joined.lower()
