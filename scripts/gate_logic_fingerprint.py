#!/usr/bin/env python3
"""O4 gate: compare path-size-v1 fingerprints of current vs base full-zip.

Both sides are computed the same way: zip central-directory entries filtered by
should_include_path (no layout RUNTIME_FINGERPRINT, no full extract).

Exit codes:
  0 — fingerprints match (logic OK to publish)
  1 — drift / error (fail the release job; ASCII diagnostics on stdout)
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from runtime_fingerprint import (  # noqa: E402
    ALGO_ID,
    RuntimeFingerprintError,
    compute_runtime_fingerprint_from_zip,
    diff_path_size_pairs,
    fingerprints_equal,
    format_pair_diff_lines,
)


def _ascii(msg: str) -> str:
    """Force ASCII for Windows runners (cp1252 console / ::warning)."""
    return msg.encode("ascii", errors="replace").decode("ascii")


def gate_logic_fingerprint(
    current_zip: Path,
    base_zip: Path,
    *,
    diff_limit: int = 20,
) -> int:
    """Compare fingerprints; return process exit code."""
    try:
        current_info = compute_runtime_fingerprint_from_zip(current_zip)
        base_info = compute_runtime_fingerprint_from_zip(base_zip)
    except (OSError, RuntimeFingerprintError, ValueError) as exc:
        print(_ascii(f"::error::O4 fingerprint gate failed: {exc}"))
        return 1

    current_fp = str(current_info["runtime_fingerprint"])
    base_fp = str(base_info["runtime_fingerprint"])
    current_n = int(current_info["file_count"])  # type: ignore[arg-type]
    base_n = int(base_info["file_count"])  # type: ignore[arg-type]

    print(_ascii(f"current_zip={current_zip}"))
    print(_ascii(f"base_zip={base_zip}"))
    print(_ascii(f"current={current_fp} files={current_n}"))
    print(_ascii(f"base   ={base_fp} files={base_n}"))
    print(_ascii(f"algo={ALGO_ID}"))

    if fingerprints_equal(current_fp, base_fp):
        print(_ascii("O4 fingerprint match - logic OK to publish"))
        return 0

    current_pairs = current_info["pairs"]  # type: ignore[assignment]
    base_pairs = base_info["pairs"]  # type: ignore[assignment]
    diff = diff_path_size_pairs(base_pairs, current_pairs)  # type: ignore[arg-type]
    only_base = list(diff["only_in_base"] or [])
    only_cur = list(diff["only_in_current"] or [])
    size_ch = list(diff["size_changed"] or [])

    print(
        _ascii(
            "O4 fingerprint DRIFT vs LogicBase - runtime lineage changed; "
            "refusing silent logic publish"
        )
    )
    print(
        _ascii(
            f"diff_counts only_in_base={len(only_base)} "
            f"only_in_current={len(only_cur)} size_changed={len(size_ch)}"
        )
    )
    for line in format_pair_diff_lines(diff, limit=diff_limit):
        print(_ascii(line))

    print(
        _ascii(
            "::error::O4 fingerprint drift vs LogicBase - "
            "build fails (runtime changed or packaging mismatch); "
            "publish full only after intentional runtime bump, do not drop logic silently"
        )
    )
    return 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--current-zip",
        type=Path,
        required=True,
        help="Built full zip (dist/jazz-scribe-*-win-x64.zip)",
    )
    p.add_argument(
        "--base-zip",
        type=Path,
        required=True,
        help="Logic base full zip from previous release",
    )
    p.add_argument(
        "--diff-limit",
        type=int,
        default=20,
        help="Max diagnostic diff lines (default 20)",
    )
    args = p.parse_args(argv)

    # Ensure child prints stay ASCII even if env forgot PYTHONUTF8.
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")

    if not args.current_zip.is_file():
        print(_ascii(f"::error::current full zip missing: {args.current_zip}"))
        return 1
    if not args.base_zip.is_file():
        print(_ascii(f"::error::base full zip missing: {args.base_zip}"))
        return 1

    return gate_logic_fingerprint(
        args.current_zip,
        args.base_zip,
        diff_limit=max(0, int(args.diff_limit)),
    )


if __name__ == "__main__":
    raise SystemExit(main())
