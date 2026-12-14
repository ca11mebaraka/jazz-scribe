#!/usr/bin/env python3
"""Compare `pip freeze` output to requirements/macos-freeze.txt (normalized)."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _parse(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if " @ " in line:
            # path/VCS installs (jazz-scribe) — ignore for etalon compare
            continue
        if "==" not in line:
            continue
        name, ver = line.split("==", 1)
        out[_norm(name)] = ver.strip()
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--etalon", type=Path, required=True)
    ap.add_argument("--actual", type=Path, required=True)
    ap.add_argument(
        "--allow-extra",
        action="store_true",
        help="Do not fail if actual has packages absent from etalon (pip/setuptools churn).",
    )
    args = ap.parse_args()
    etalon = _parse(args.etalon.read_text(encoding="utf-8"))
    actual = _parse(args.actual.read_text(encoding="utf-8"))
    # Always ignore the editable/path product install.
    actual.pop(_norm("jazz-scribe"), None)
    etalon.pop(_norm("jazz-scribe"), None)

    # ensurepip / bootstrap tooling: often present or absent depending on pip
    # version and PBS layout; never treat as ASR pin drift.
    soft_tooling = {_norm(x) for x in ("pip", "setuptools", "wheel")}

    missing = sorted(k for k in etalon if k not in actual and k not in soft_tooling)
    soft_missing = sorted(k for k in etalon if k not in actual and k in soft_tooling)
    drift = sorted(
        k
        for k in etalon
        if k in actual and actual[k] != etalon[k] and k not in soft_tooling
    )
    extra = sorted(k for k in actual if k not in etalon)

    ok = True
    if soft_missing:
        print("note: soft-missing tooling (ignored):", ", ".join(soft_missing))
    if missing:
        ok = False
        print("MISSING in actual freeze:", ", ".join(missing), file=sys.stderr)
    if drift:
        ok = False
        for k in drift:
            print(f"VERSION drift {k}: etalon={etalon[k]} actual={actual[k]}", file=sys.stderr)
    if extra and not args.allow_extra:
        hard_extra = [k for k in extra if k not in soft_tooling]
        if hard_extra:
            ok = False
            print("EXTRA in actual freeze:", ", ".join(hard_extra), file=sys.stderr)
        else:
            print("note: extra ignored:", ", ".join(extra))
    elif extra:
        print("note: extra packages:", ", ".join(extra))

    if ok:
        print(f"macos freeze OK ({len(etalon)} pinned packages matched)")
        return 0
    print(
        "macos freeze MISMATCH — update requirements/macos-freeze.txt from CI artifact "
        "macos-pip-freeze.txt after reviewing drift.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
