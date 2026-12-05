#!/usr/bin/env python3
"""Compare two portable build folders (manifest.json + optional pip-freeze.txt).

Exit 0 when composition and pinned dependency versions match.
Timestamps / zip byte identity may differ; we compare entry path/size/sha256
and pip freeze lines (normalized).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _load_manifest(folder: Path) -> dict:
    path = folder / "manifest.json"
    if not path.is_file():
        raise FileNotFoundError(f"missing {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _load_freeze(folder: Path) -> list[str] | None:
    path = folder / "pip-freeze.txt"
    if not path.is_file():
        return None
    lines = []
    for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        # Editable installs vary by absolute path — normalize.
        if ln.startswith("-e ") or " @ " in ln:
            if "jazz-scribe" in ln.lower():
                lines.append("jazz-scribe==EDITABLE")
            continue
        lines.append(ln)
    return sorted(lines)


def compare(a: Path, b: Path) -> dict:
    ma, mb = _load_manifest(a), _load_manifest(b)
    map_a = {e["path"]: e for e in ma.get("entries") or [] if not e.get("dir")}
    map_b = {e["path"]: e for e in mb.get("entries") or [] if not e.get("dir")}
    only_a = sorted(set(map_a) - set(map_b))
    only_b = sorted(set(map_b) - set(map_a))
    changed: list[dict[str, object]] = []
    for path in sorted(set(map_a) & set(map_b)):
        ea, eb = map_a[path], map_b[path]
        if ea.get("sha256") != eb.get("sha256") or ea.get("size") != eb.get("size"):
            changed.append(
                {
                    "path": path,
                    "a_size": ea.get("size"),
                    "b_size": eb.get("size"),
                    "a_sha256": ea.get("sha256"),
                    "b_sha256": eb.get("sha256"),
                }
            )

    freeze_a, freeze_b = _load_freeze(a), _load_freeze(b)
    freeze_drift: dict[str, object] = {"present": False}
    if freeze_a is not None and freeze_b is not None:
        freeze_drift = {
            "present": True,
            "only_a": sorted(set(freeze_a) - set(freeze_b)),
            "only_b": sorted(set(freeze_b) - set(freeze_a)),
        }

    # Allow zip_sha256 to differ (mtime inside zip); composition is the gate.
    ok = not only_a and not only_b and not changed
    if freeze_drift.get("present"):
        ok = ok and not freeze_drift.get("only_a") and not freeze_drift.get("only_b")

    return {
        "ok": ok,
        "a_zip_sha256": ma.get("zip_sha256"),
        "b_zip_sha256": mb.get("zip_sha256"),
        "zip_bytes_identical": ma.get("zip_sha256") == mb.get("zip_sha256"),
        "only_in_a": only_a,
        "only_in_b": only_b,
        "content_changed": changed,
        "pip_freeze_drift": freeze_drift,
        "summary": {
            "only_a": len(only_a),
            "only_b": len(only_b),
            "changed": len(changed),
        },
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("build_a", type=Path)
    p.add_argument("build_b", type=Path)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument(
        "--allow-zip-byte-diff",
        action="store_true",
        default=True,
        help="Do not fail when whole-zip sha differs (default: true)",
    )
    args = p.parse_args(argv)
    report = compare(args.build_a, args.build_b)
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        sys.stdout.write(text)
    if not report["ok"]:
        print("DRIFT: portable builds differ", file=sys.stderr)
        return 1
    print("OK: portable composition + pip freeze match")
    if not report.get("zip_bytes_identical"):
        print("note: whole-zip sha256 differs (timestamps); composition OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
