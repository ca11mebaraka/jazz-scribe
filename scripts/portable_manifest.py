#!/usr/bin/env python3
"""Build a deterministic file manifest for a portable zip (paths + sizes + sha256)."""

from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path


def manifest_from_zip(zip_path: Path) -> dict:
    entries: list[dict[str, object]] = []
    with zipfile.ZipFile(zip_path) as zf:
        for info in sorted(zf.infolist(), key=lambda i: i.filename.replace("\\", "/")):
            name = info.filename.replace("\\", "/")
            if name.endswith("/"):
                entries.append({"path": name, "size": 0, "sha256": None, "dir": True})
                continue
            data = zf.read(info)
            entries.append(
                {
                    "path": name,
                    "size": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "dir": False,
                }
            )
    return {
        "zip": zip_path.name,
        "zip_sha256": hashlib.sha256(zip_path.read_bytes()).hexdigest(),
        "zip_size": zip_path.stat().st_size,
        "entry_count": len(entries),
        "entries": entries,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("zip_path", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)
    doc = manifest_from_zip(args.zip_path)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    print(
        f"manifest {args.out}: {doc['entry_count']} entries, "
        f"zip_sha256={doc['zip_sha256'][:12]}…"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
