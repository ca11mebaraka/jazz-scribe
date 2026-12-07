"""Regression tests for scripts/gate_logic_fingerprint.py (O4, no 380MB zips)."""

from __future__ import annotations

import importlib.util
import json
import sys
import zipfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _ROOT / "scripts"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_fp = _load("runtime_fingerprint", _SCRIPTS / "runtime_fingerprint.py")
_build = _load("build_logic_package", _SCRIPTS / "build_logic_package.py")
_gate = _load("gate_logic_fingerprint", _SCRIPTS / "gate_logic_fingerprint.py")

gate_logic_fingerprint = _gate.gate_logic_fingerprint
compute_runtime_fingerprint_from_zip = _fp.compute_runtime_fingerprint_from_zip
fingerprints_equal = _fp.fingerprints_equal
build_logic_package = _build.build_logic_package


def _write_runtime_tree(
    root: Path, *, py_payload: bytes, extra_code: str, version: str = "0.1.27"
) -> None:
    py = root / "runtime" / "python"
    node = root / "runtime" / "node"
    py.mkdir(parents=True, exist_ok=True)
    node.mkdir(parents=True, exist_ok=True)
    (root / "bridge" / "browser").mkdir(parents=True, exist_ok=True)
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (py / "python.exe").write_bytes(py_payload)
    (node / "node.exe").write_bytes(b"node-bin")
    # Product code (not in fingerprint).
    pkg = py / "Lib" / "site-packages" / "jazz_scribe"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "app.py").write_text(extra_code, encoding="utf-8")
    (root / "jazz-scribe.cmd").write_text("@echo off\n", encoding="utf-8")
    (root / "VERSION").write_text(f"{version}\n", encoding="ascii")
    (root / "bridge" / "browser" / "join_host.bundle.js").write_text(
        extra_code, encoding="utf-8"
    )
    (root / "scripts" / "update-jazz-scribe.ps1").write_text("# updater\n", encoding="utf-8")


def _make_full_zip(path: Path, root: Path) -> None:
    if path.exists():
        path.unlink()
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for abs_path in root.rglob("*"):
            if not abs_path.is_file():
                continue
            rel = abs_path.relative_to(root).as_posix()
            zf.write(abs_path, arcname=rel)


def test_gate_same_runtime_different_code_publishes(tmp_path: Path) -> None:
    base_root = tmp_path / "base"
    cur_root = tmp_path / "current"
    _write_runtime_tree(base_root, py_payload=b"PYRT", extra_code="old\n")
    _write_runtime_tree(cur_root, py_payload=b"PYRT", extra_code="new logic\n")
    base_zip = tmp_path / "base-full.zip"
    cur_zip = tmp_path / "cur-full.zip"
    _make_full_zip(base_zip, base_root)
    _make_full_zip(cur_zip, cur_root)

    base_fp = compute_runtime_fingerprint_from_zip(base_zip)
    cur_fp = compute_runtime_fingerprint_from_zip(cur_zip)
    assert fingerprints_equal(
        str(base_fp["runtime_fingerprint"]), str(cur_fp["runtime_fingerprint"])
    )
    assert base_fp["file_count"] == cur_fp["file_count"]

    rc = gate_logic_fingerprint(cur_zip, base_zip)
    assert rc == 0


def test_gate_runtime_drift_fails_loudly(tmp_path: Path, capsys) -> None:
    base_root = tmp_path / "base"
    cur_root = tmp_path / "current"
    _write_runtime_tree(base_root, py_payload=b"PYRT-A", extra_code="same\n")
    _write_runtime_tree(cur_root, py_payload=b"PYRT-BB", extra_code="same\n")
    base_zip = tmp_path / "base-full.zip"
    cur_zip = tmp_path / "cur-full.zip"
    _make_full_zip(base_zip, base_root)
    _make_full_zip(cur_zip, cur_root)

    rc = gate_logic_fingerprint(cur_zip, base_zip)
    assert rc != 0
    out = capsys.readouterr().out
    assert "DRIFT" in out or "drift" in out.lower()
    assert "size_changed:" in out or "only_in_" in out
    assert "sha256:" in out
    # ASCII-only diagnostics (no Cyrillic in gate output).
    assert all(ord(ch) < 128 for ch in out)


def test_logic_manifest_fingerprint_matches_full_zip(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    base_dir = tmp_path / "base"
    _write_runtime_tree(out_dir, py_payload=b"RT", extra_code="v27\n", version="0.1.27")
    _write_runtime_tree(base_dir, py_payload=b"RT", extra_code="v26\n", version="0.1.26")

    # Extra layout-only runtime file that would poison a directory walk if zipped without it.
    orphan = out_dir / "runtime" / "python" / "orphan_only_in_layout.bin"
    orphan.write_bytes(b"orphan")

    full_zip = tmp_path / "full.zip"
    # Zip without the orphan → installed runtime fingerprint excludes it.
    with zipfile.ZipFile(full_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for abs_path in out_dir.rglob("*"):
            if not abs_path.is_file() or abs_path == orphan:
                continue
            zf.write(abs_path, arcname=abs_path.relative_to(out_dir).as_posix())

    zip_fp = str(compute_runtime_fingerprint_from_zip(full_zip)["runtime_fingerprint"])
    dir_fp = str(_fp.compute_runtime_fingerprint(out_dir)["runtime_fingerprint"])
    assert not fingerprints_equal(zip_fp, dir_fp)

    logic_zip = tmp_path / "logic.zip"
    manifest = build_logic_package(
        out_dir,
        version="0.1.27",
        base_version="0.1.26",
        out_zip=logic_zip,
        base_dir=base_dir,
        write_fingerprint_file=False,
        fingerprint_from_zip=full_zip,
    )
    assert fingerprints_equal(str(manifest["runtime_fingerprint"]), zip_fp)
    assert not fingerprints_equal(str(manifest["runtime_fingerprint"]), dir_fp)

    with zipfile.ZipFile(logic_zip) as zf:
        doc = json.loads(zf.read("logic-manifest.json").decode("utf-8"))
    assert fingerprints_equal(str(doc["runtime_fingerprint"]), zip_fp)


def test_gate_cli_main_drift_exit(tmp_path: Path) -> None:
    base_root = tmp_path / "base"
    cur_root = tmp_path / "current"
    _write_runtime_tree(base_root, py_payload=b"A", extra_code="x\n")
    _write_runtime_tree(cur_root, py_payload=b"BB", extra_code="x\n")
    base_zip = tmp_path / "base.zip"
    cur_zip = tmp_path / "cur.zip"
    _make_full_zip(base_zip, base_root)
    _make_full_zip(cur_zip, cur_root)
    rc = _gate.main(["--current-zip", str(cur_zip), "--base-zip", str(base_zip)])
    assert rc != 0
