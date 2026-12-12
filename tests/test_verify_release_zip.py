"""Structural gates for portable zip verifier (no Windows runtime)."""

from __future__ import annotations

import importlib.util
import io
import sys
import zipfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "verify_release_zip",
    _ROOT / "scripts" / "verify_release_zip.py",
)
assert _SPEC and _SPEC.loader
_mod = importlib.util.module_from_spec(_SPEC)
sys.modules["verify_release_zip"] = _mod
_SPEC.loader.exec_module(_mod)
REQUIRED_MARKERS = _mod.REQUIRED_MARKERS
REQUIRED_SUFFIXES = _mod.REQUIRED_SUFFIXES
load_required_portable_paths = _mod.load_required_portable_paths
verify = _mod.verify


def _write_minimal_zip(path: Path, *, with_numpy2_smell: bool = False) -> None:
    names = [
        "jazz-scribe.cmd",
        "jazz-scribe.ps1",
        "VERSION",
        "scripts/update-jazz-scribe.ps1",
        "scripts/update-jazz-scribe.cmd",
        "runtime/python/python.exe",
        "bridge/browser/join_host.bundle.js",
        "bridge/scripts/selftest_audio_spike_host.esm.js",
        "models/manifest.json",
        "packaging/ollama.manifest.json",
        "LICENSE",
        "README.txt",
        "config/asr_glossary.toml",
        "config/glossaries/manifest.toml",
        "config/glossaries/builtin/00-core.toml",
        "config/jazz-scribe.toml.example",
        "config/selftest.toml",
        "docs/cli-options-ru.md",
        "docs/cli-options-en.md",
        "examples/mock-first-meeting/run.cmd",
        "runtime/python/VCOMP140.DLL",
        "runtime/python/MSVCP140.dll",
        "runtime/python/VCRUNTIME140.dll",
        "runtime/python/VCRUNTIME140_1.dll",
        "runtime/python/Lib/site-packages/gigaam/__init__.py",
        "runtime/python/Lib/site-packages/torch/__init__.py",
        "runtime/python/Lib/site-packages/faster_whisper/__init__.py",
        "runtime/python/Lib/site-packages/ctranslate2/__init__.py",
        "runtime/python/Lib/site-packages/onnxruntime/__init__.py",
        "runtime/python/Lib/site-packages/numpy/__init__.py",
    ]
    with zipfile.ZipFile(path, "w") as zf:
        for name in names:
            data = b"0.1.22" if name == "VERSION" else b"x"
            zf.writestr(name, data)
        if with_numpy2_smell:
            zf.writestr("runtime/python/Lib/site-packages/numpy/_core/x.py", b"x")


def test_required_suffixes_include_spike_and_ps1() -> None:
    assert "jazz-scribe.ps1" in REQUIRED_SUFFIXES
    assert "bridge/scripts/selftest_audio_spike_host.esm.js" in REQUIRED_SUFFIXES
    assert "packaging/ollama.manifest.json" in REQUIRED_SUFFIXES
    assert "config/asr_glossary.toml" in REQUIRED_SUFFIXES
    assert "config/glossaries/manifest.toml" in REQUIRED_SUFFIXES
    assert any("onnxruntime" in m for m in REQUIRED_MARKERS)
    assert any("ctranslate2" in m for m in REQUIRED_MARKERS)
    assert any("numpy" in m for m in REQUIRED_MARKERS)
    assert any("config/glossaries/builtin" in m for m in REQUIRED_MARKERS)


def test_verify_flags_missing_glossary_config(tmp_path: Path) -> None:
    zpath = tmp_path / "no-glossary.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name in [
            "jazz-scribe.cmd",
            "jazz-scribe.ps1",
            "VERSION",
            "scripts/update-jazz-scribe.ps1",
            "scripts/update-jazz-scribe.cmd",
            "runtime/python/python.exe",
            "bridge/browser/join_host.bundle.js",
            "bridge/scripts/selftest_audio_spike_host.esm.js",
            "models/manifest.json",
            "packaging/ollama.manifest.json",
            "LICENSE",
            "README.txt",
            "runtime/python/VCOMP140.DLL",
            "runtime/python/MSVCP140.dll",
            "runtime/python/VCRUNTIME140.dll",
            "runtime/python/VCRUNTIME140_1.dll",
            "runtime/python/Lib/site-packages/gigaam/__init__.py",
            "runtime/python/Lib/site-packages/torch/__init__.py",
            "runtime/python/Lib/site-packages/faster_whisper/__init__.py",
            "runtime/python/Lib/site-packages/ctranslate2/__init__.py",
            "runtime/python/Lib/site-packages/onnxruntime/__init__.py",
            "runtime/python/Lib/site-packages/numpy/__init__.py",
        ]:
            zf.writestr(name, b"0.1.34" if name == "VERSION" else b"x")
    zpath.write_bytes(buf.getvalue())
    errs = verify(zpath, expect_version="0.1.34")
    assert any("asr_glossary.toml" in e for e in errs), errs
    assert any("glossaries/manifest.toml" in e or "glossaries/builtin" in e for e in errs), errs


def test_required_suffixes_include_vc_runtime() -> None:
    # torchaudio needs VCOMP140.DLL; a zip without it fails on clean Windows.
    for dll in ("VCOMP140.DLL", "MSVCP140.dll", "VCRUNTIME140.dll", "VCRUNTIME140_1.dll"):
        assert f"runtime/python/{dll}" in REQUIRED_SUFFIXES


def test_verify_flags_missing_vc_runtime(tmp_path: Path) -> None:
    zpath = tmp_path / "no-crt.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name in [
            "jazz-scribe.cmd",
            "jazz-scribe.ps1",
            "VERSION",
            "scripts/update-jazz-scribe.ps1",
            "scripts/update-jazz-scribe.cmd",
            "runtime/python/python.exe",
            "bridge/browser/join_host.bundle.js",
            "bridge/scripts/selftest_audio_spike_host.esm.js",
            "models/manifest.json",
            "packaging/ollama.manifest.json",
            "LICENSE",
            "README.txt",
            "runtime/python/Lib/site-packages/gigaam/__init__.py",
            "runtime/python/Lib/site-packages/torch/__init__.py",
            "runtime/python/Lib/site-packages/faster_whisper/__init__.py",
            "runtime/python/Lib/site-packages/ctranslate2/__init__.py",
            "runtime/python/Lib/site-packages/onnxruntime/__init__.py",
            "runtime/python/Lib/site-packages/numpy/__init__.py",
        ]:
            zf.writestr(name, b"0.1.24" if name == "VERSION" else b"x")
    zpath.write_bytes(buf.getvalue())
    errs = verify(zpath, expect_version="0.1.24")
    assert any("VCOMP140.DLL" in e for e in errs), errs


def test_verify_accepts_complete_layout(tmp_path: Path) -> None:
    zpath = tmp_path / "jazz-scribe-0.1.22-win-x64.zip"
    _write_minimal_zip(zpath)
    errs = verify(zpath, expect_version="0.1.22")
    hard = [e for e in errs if not e.startswith("WARNING")]
    assert hard == [], hard


def test_required_portable_paths_manifest_hard_only() -> None:
    hard, soft = load_required_portable_paths()
    assert "docs/cli-options-ru.md" in hard
    assert "docs/cli-options-en.md" in hard
    assert "examples/mock-first-meeting/run.cmd" in hard
    assert "config/jazz-scribe.toml.example" in hard
    assert "config/selftest.toml" in hard
    assert soft == []
    # Glossaries must not be duplicated in the docs gate.
    assert not any("glossaries" in p or "asr_glossary" in p for p in hard)
    assert not any(p.startswith("evals") for p in hard)


def test_verify_flags_missing_cli_options_docs(tmp_path: Path) -> None:
    zpath = tmp_path / "no-cli-docs.zip"
    _write_minimal_zip(zpath)
    # Remove cli-options by rewriting without them.
    buf = io.BytesIO()
    with zipfile.ZipFile(zpath, "r") as src, zipfile.ZipFile(buf, "w") as dst:
        for info in src.infolist():
            if "cli-options" in info.filename:
                continue
            dst.writestr(info, src.read(info.filename))
    zpath.write_bytes(buf.getvalue())
    errs = verify(zpath, expect_version="0.1.22")
    assert any("cli-options-ru.md" in e for e in errs), errs


def test_verify_flags_missing_spike(tmp_path: Path) -> None:
    zpath = tmp_path / "bad.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("jazz-scribe.cmd", b"x")
        zf.writestr("VERSION", b"0.1.22")
    zpath.write_bytes(buf.getvalue())
    errs = verify(zpath, expect_version="0.1.22")
    assert any("selftest_audio_spike_host.esm.js" in e for e in errs)

def test_verify_accepts_lowercase_vcruntime(tmp_path: Path) -> None:
    """The embeddable CPython ships vcruntime140.dll in lowercase.

    Windows paths are case-insensitive, so the required-path check must be too:
    a case-sensitive compare rejects a perfectly good zip.
    """
    zpath = tmp_path / "lower.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name in [
            "jazz-scribe.cmd",
            "jazz-scribe.ps1",
            "VERSION",
            "scripts/update-jazz-scribe.ps1",
            "scripts/update-jazz-scribe.cmd",
            "runtime/python/python.exe",
            "runtime/python/vcomp140.dll",
            "runtime/python/msvcp140.dll",
            "runtime/python/vcruntime140.dll",
            "runtime/python/vcruntime140_1.dll",
            "bridge/browser/join_host.bundle.js",
            "bridge/scripts/selftest_audio_spike_host.esm.js",
            "models/manifest.json",
            "packaging/ollama.manifest.json",
            "LICENSE",
            "README.txt",
            "config/asr_glossary.toml",
            "config/glossaries/manifest.toml",
            "config/glossaries/builtin/00-core.toml",
            "config/jazz-scribe.toml.example",
            "config/selftest.toml",
            "docs/cli-options-ru.md",
            "docs/cli-options-en.md",
            "examples/mock-first-meeting/run.cmd",
            "runtime/python/Lib/site-packages/gigaam/__init__.py",
            "runtime/python/Lib/site-packages/torch/__init__.py",
            "runtime/python/Lib/site-packages/faster_whisper/__init__.py",
            "runtime/python/Lib/site-packages/ctranslate2/__init__.py",
            "runtime/python/Lib/site-packages/onnxruntime/__init__.py",
            "runtime/python/Lib/site-packages/numpy/__init__.py",
        ]:
            zf.writestr(name, b"0.1.24" if name == "VERSION" else b"x")
    zpath.write_bytes(buf.getvalue())
    errs = verify(zpath, expect_version="0.1.24")
    hard = [e for e in errs if not e.startswith("WARNING")]
    assert hard == [], hard
