#!/usr/bin/env python3
"""Fail if playwright-core / Chromium revision disagree with packaging pin + lockfile."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


def _parse_pin(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def _lock_playwright_version(lock: Path) -> str:
    data = json.loads(lock.read_text(encoding="utf-8"))
    pkgs = data.get("packages") or {}
    for key, meta in pkgs.items():
        if key.endswith("node_modules/playwright-core") or key == "node_modules/playwright-core":
            ver = str(meta.get("version") or "").strip()
            if ver:
                return ver
    # npm lock v1 fallback
    deps = (data.get("dependencies") or {}).get("playwright-core") or {}
    ver = str(deps.get("version") or "").strip()
    if ver:
        return ver
    raise SystemExit(f"playwright-core version not found in {lock}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", type=Path, default=Path.cwd())
    ap.add_argument(
        "--bridge-dir",
        type=Path,
        default=None,
        help="bridge/ with node_modules (default: <repo>/bridge).",
    )
    ap.add_argument(
        "--browsers-path",
        type=Path,
        default=None,
        help="PLAYWRIGHT_BROWSERS_PATH after `install chromium` (optional check).",
    )
    args = ap.parse_args()
    repo = args.repo
    bridge = args.bridge_dir or (repo / "bridge")
    pin = _parse_pin(repo / "packaging" / "macos-playwright.pin")
    expected_ver = pin["playwright_core_version"]
    expected_rev = pin["chromium_revision"]
    lock_path = bridge / "package-lock.json"
    if not lock_path.is_file():
        lock_path = repo / "bridge" / "package-lock.json"
    lock_ver = _lock_playwright_version(lock_path)
    if lock_ver != expected_ver:
        print(
            f"FAIL: package-lock playwright-core={lock_ver} != pin {expected_ver}",
            file=sys.stderr,
        )
        return 1

    browsers_json = bridge / "node_modules" / "playwright-core" / "browsers.json"
    if not browsers_json.is_file():
        print(f"FAIL: missing {browsers_json} (run npm ci in bridge/)", file=sys.stderr)
        return 1
    data = json.loads(browsers_json.read_text(encoding="utf-8"))
    rev = None
    for b in data.get("browsers") or []:
        if b.get("name") == "chromium":
            rev = str(b.get("revision"))
            break
    if rev != expected_rev:
        print(
            f"FAIL: playwright-core chromium revision={rev!r} != pin {expected_rev!r}",
            file=sys.stderr,
        )
        return 1
    print(f"playwright-core={lock_ver} chromium_revision={rev} OK (matches pin)")

    if args.browsers_path is not None:
        root = args.browsers_path
        if not root.is_dir():
            print(f"FAIL: browsers path missing: {root}", file=sys.stderr)
            return 1
        # Playwright lays out chromium-<revision>/…
        hits = list(root.glob(f"chromium-{expected_rev}*")) + list(
            root.glob(f"**/chromium-{expected_rev}*")
        )
        # Also accept nested chrome-mac / chrome-mac-arm64 markers.
        if not hits:
            text = "\n".join(p.name for p in root.rglob("*") if p.is_dir())
            if not re.search(rf"chromium[-_]{re.escape(expected_rev)}", text):
                print(
                    f"FAIL: installed browsers under {root} lack chromium revision {expected_rev}",
                    file=sys.stderr,
                )
                return 1
        print(f"installed Chromium revision {expected_rev} present under {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
