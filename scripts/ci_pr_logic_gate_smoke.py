#!/usr/bin/env python3
"""PR smoke: synthetic logic package + real O4 gate (no prior-release download).

Builds two tiny full zips (matching runtime + drifted runtime), builds a logic
zip from a fake portable layout via build_logic_package (same contract as
package-windows.ps1 -PackageKind logic without -SkipLogic), then:

  1) gate_logic_fingerprint(match) must exit 0
  2) gate_logic_fingerprint(drift) must exit 1  (negative proof)

ASCII-only stdout for Windows runners (cp1252).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import sys
import zipfile
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
_ROOT = _SCRIPTS.parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))


def _ascii(msg: str) -> str:
    return msg.encode("ascii", errors="replace").decode("ascii")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _write_layout(
    root: Path,
    *,
    version: str,
    py_payload: bytes,
    code: str,
) -> None:
    py = root / "runtime" / "python"
    node = root / "runtime" / "node"
    py.mkdir(parents=True, exist_ok=True)
    node.mkdir(parents=True, exist_ok=True)
    (root / "bridge" / "browser").mkdir(parents=True, exist_ok=True)
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (py / "python.exe").write_bytes(py_payload)
    (node / "node.exe").write_bytes(b"node-bin")
    pkg = py / "Lib" / "site-packages" / "jazz_scribe"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "app.py").write_text(code, encoding="utf-8")
    (root / "jazz-scribe.cmd").write_text("@echo off\r\n", encoding="ascii")
    (root / "VERSION").write_text(version + "\n", encoding="ascii")
    (root / "bridge" / "browser" / "join_host.bundle.js").write_text(
        code, encoding="utf-8"
    )
    (root / "scripts" / "update-jazz-scribe.ps1").write_text(
        "#Requires -Version 5.1\n", encoding="ascii"
    )


def _zip_tree(src: Path, dest: Path) -> None:
    if dest.exists():
        dest.unlink()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for abs_path in sorted(src.rglob("*")):
            if not abs_path.is_file():
                continue
            zf.write(abs_path, arcname=abs_path.relative_to(src).as_posix())


def run_smoke(work: Path) -> int:
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    _fp = _load("runtime_fingerprint", _SCRIPTS / "runtime_fingerprint.py")
    _build = _load("build_logic_package", _SCRIPTS / "build_logic_package.py")
    _gate = _load("gate_logic_fingerprint", _SCRIPTS / "gate_logic_fingerprint.py")

    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True, exist_ok=True)

    base = work / "base-layout"
    current = work / "current-layout"
    drift = work / "drift-layout"
    _write_layout(base, version="0.1.28", py_payload=b"PYRT", code="base\n")
    _write_layout(current, version="0.1.29", py_payload=b"PYRT", code="newer logic\n")
    _write_layout(drift, version="0.1.29", py_payload=b"PYRT-DRIFT", code="newer logic\n")

    base_zip = work / "base-full.zip"
    current_zip = work / "current-full.zip"
    drift_zip = work / "drift-full.zip"
    _zip_tree(base, base_zip)
    _zip_tree(current, current_zip)
    _zip_tree(drift, drift_zip)

    logic_zip = work / "jazz-scribe-0.1.29-win-x64-logic.zip"
    print(_ascii("Building synthetic logic package (PackageKind=logic contract)..."))
    manifest = _build.build_logic_package(
        current,
        version="0.1.29",
        base_version="0.1.28",
        out_zip=logic_zip,
        base_dir=base,
        write_fingerprint_file=False,
        fingerprint_from_zip=current_zip,
    )
    if not logic_zip.is_file():
        print(_ascii("::error::logic zip missing after build_logic_package"))
        return 1
    with zipfile.ZipFile(logic_zip) as zf:
        doc = json.loads(zf.read("logic-manifest.json").decode("utf-8"))
    print(
        _ascii(
            "logic_ok size={} fingerprint={} files={}".format(
                logic_zip.stat().st_size,
                doc.get("runtime_fingerprint"),
                len(doc.get("files") or []),
            )
        )
    )
    assert _fp.fingerprints_equal(
        str(manifest["runtime_fingerprint"]),
        str(doc["runtime_fingerprint"]),
    )

    print(_ascii("O4 gate: matching synthetic full zips (expect exit 0)..."))
    rc_ok = _gate.gate_logic_fingerprint(current_zip, base_zip)
    if rc_ok != 0:
        print(_ascii(f"::error::expected match gate exit 0, got {rc_ok}"))
        return 1
    print(_ascii("O4 match OK exit=0"))

    print(_ascii("O4 gate NEGATIVE: drifted runtime (expect exit 1)..."))
    rc_bad = _gate.gate_logic_fingerprint(drift_zip, base_zip)
    if rc_bad == 0:
        print(
            _ascii(
                "::error::NEGATIVE CHECK FAILED: drift gate returned 0 "
                "(would silently allow logic publish)"
            )
        )
        return 1
    if rc_bad != 1:
        print(_ascii(f"::error::expected drift gate exit 1, got {rc_bad}"))
        return 1
    print(_ascii("O4 NEGATIVE OK exit=1 (drift caught)"))
    print(_ascii("ci_pr_logic_gate_smoke PASS"))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--work-dir",
        type=Path,
        default=_ROOT / "dist" / "ci-pr-logic-gate",
        help="Scratch directory for synthetic layouts/zips",
    )
    args = p.parse_args(argv)
    try:
        return run_smoke(args.work_dir)
    except Exception as exc:  # noqa: BLE001 — CI smoke must fail loudly
        print(_ascii(f"::error::ci_pr_logic_gate_smoke failed: {exc}"))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
