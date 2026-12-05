#!/usr/bin/env python3
"""Generate a minimal CycloneDX-like SBOM JSON for jazz-scribe (Python + bridge npm).

No external deps. Output: packaging/sbom.json (committed) or stdout with --stdout.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _pip_freeze() -> list[dict[str, str]]:
    try:
        out = subprocess.check_output(
            [sys.executable, "-m", "pip", "freeze"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return []
    comps: list[dict[str, str]] = []
    for line in out.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or " @ " in line:
            # Skip editable/VCS lines for stable SBOM.
            if line.startswith("-e ") or " @ " in line:
                name = "jazz-scribe" if "jazz-scribe" in line else line
                comps.append({"type": "library", "name": name, "version": "editable"})
            continue
        if "==" in line:
            name, ver = line.split("==", 1)
            comps.append({"type": "library", "name": name, "version": ver})
    return comps


def _npm_lock_deps() -> list[dict[str, str]]:
    lock = ROOT / "bridge" / "package-lock.json"
    if not lock.is_file():
        return []
    data = json.loads(lock.read_text(encoding="utf-8"))
    comps: list[dict[str, str]] = []
    packages = data.get("packages") or {}
    for path, meta in packages.items():
        if path == "":
            continue
        name = path.split("node_modules/")[-1]
        ver = str(meta.get("version") or "")
        if name and ver:
            comps.append({"type": "library", "name": name, "version": ver})
    return comps


def build_sbom() -> dict:
    components = _pip_freeze() + _npm_lock_deps()
    # De-dupe by name@version
    seen: set[str] = set()
    unique: list[dict[str, str]] = []
    for c in components:
        key = f"{c['name']}@{c['version']}"
        if key in seen:
            continue
        seen.add(key)
        unique.append(c)
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "timestamp": (
                datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            ),
            "component": {
                "type": "application",
                "name": "jazz-scribe",
                "version": _project_version(),
            },
            "notes": (
                "Minimal SBOM for CI/portable hygiene. Python pins from the current "
                "environment + bridge package-lock.json. ASR extras (torch/gigaam) appear "
                "only when installed in the generating environment."
            ),
        },
        "components": unique,
    }


def _project_version() -> str:
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    for line in pyproject.splitlines():
        if line.strip().startswith("version"):
            return line.split("=", 1)[1].strip().strip('"')
    return "0.0.0"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stdout",
        action="store_true",
        help="Print JSON to stdout instead of packaging/sbom.json",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "packaging" / "sbom.json",
        help="Output path (default: packaging/sbom.json)",
    )
    args = parser.parse_args(argv)
    doc = build_sbom()
    text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    if args.stdout:
        sys.stdout.write(text)
        return 0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print(f"wrote {args.out} ({len(doc['components'])} components)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
