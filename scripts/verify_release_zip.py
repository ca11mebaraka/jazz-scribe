#!/usr/bin/env python3
"""Structural checks for a jazz-scribe portable win-x64 zip (Linux/mac/Windows).

Does not execute Windows python.exe. Use release dry-run on windows-latest for
runtime import/self-check. Exit 0 when composition gates pass.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover — py<3.11
    tomllib = None  # type: ignore[assignment]

# Soft/hard GitHub Releases asset gates.
SOFT_MAX = 1610612736  # 1.5 GiB
HARD_MAX = 2147483648  # 2 GiB

REQUIRED_SUFFIXES = (
    "jazz-scribe.cmd",
    "jazz-scribe.ps1",
    "VERSION",
    "scripts/update-jazz-scribe.ps1",
    "scripts/update-jazz-scribe.cmd",
    "runtime/python/python.exe",
    # VC++ runtime next to python.exe: torchaudio's libtorchaudio.pyd needs
    # VCOMP140.DLL, which a clean Windows install does not have in System32.
    # Without these the zip only works on machines with the VS toolchain.
    "runtime/python/VCOMP140.DLL",
    "runtime/python/MSVCP140.dll",
    "runtime/python/VCRUNTIME140.dll",
    "runtime/python/VCRUNTIME140_1.dll",
    "bridge/browser/join_host.bundle.js",
    # Prebuilt before npm prune — live selftest must not call pruned esbuild/npx.
    "bridge/scripts/selftest_audio_spike_host.esm.js",
    "models/manifest.json",
    "packaging/ollama.manifest.json",
    "LICENSE",
    "README.txt",
    # Opt-in glossary packs shipped next to prompts (not product default polish).
    "config/asr_glossary.toml",
    "config/glossaries/manifest.toml",
)

REQUIRED_MARKERS = (
    "runtime/python/Lib/site-packages/gigaam/",
    "runtime/python/Lib/site-packages/torch/",
    "runtime/python/Lib/site-packages/faster_whisper/",
    "runtime/python/Lib/site-packages/ctranslate2/",
    "runtime/python/Lib/site-packages/onnxruntime/",
    "runtime/python/Lib/site-packages/numpy/",
    "config/glossaries/builtin/",
)

_SCRIPTS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SCRIPTS_DIR.parent
_DEFAULT_DOCS_MANIFEST = _REPO_ROOT / "packaging" / "required-portable-paths.toml"


def _norm(name: str) -> str:
    return name.replace("\\", "/")


def load_required_portable_paths(
    manifest: Path | None = None,
) -> tuple[list[str], list[str]]:
    """Return (hard_paths, soft_paths) from packaging/required-portable-paths.toml."""
    path = manifest or _DEFAULT_DOCS_MANIFEST
    if not path.is_file():
        return [], []
    if tomllib is None:
        raise RuntimeError("tomllib required (Python 3.11+) to read required-portable-paths.toml")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    hard = [str(p).replace("\\", "/") for p in (data.get("hard") or {}).get("paths") or []]
    soft = [str(p).replace("\\", "/") for p in (data.get("soft") or {}).get("paths") or []]
    return hard, soft


def _has_path(names: list[str], required: str) -> bool:
    low = required.casefold()
    if required.endswith("/"):
        return any(
            n.casefold() == low
            or n.casefold().startswith(low)
            or f"/{low}" in f"/{n.casefold()}"
            for n in names
        )
    return any(n.casefold() == low or n.casefold().endswith("/" + low) for n in names)


def verify(
    zip_path: Path,
    *,
    expect_version: str | None = None,
    docs_manifest: Path | None = None,
    strict_docs: bool = False,
) -> list[str]:
    errors: list[str] = []
    size = zip_path.stat().st_size
    if size > HARD_MAX:
        errors.append(f"zip size {size} exceeds GitHub hard limit {HARD_MAX}")
    elif size > SOFT_MAX:
        errors.append(f"WARNING soft size gate: {size} > {SOFT_MAX}")

    with zipfile.ZipFile(zip_path) as zf:
        names = [_norm(n) for n in zf.namelist()]

        def has_suffix(suf: str) -> bool:
            return _has_path(names, suf)

        for suf in REQUIRED_SUFFIXES:
            if not has_suffix(suf):
                errors.append(f"missing required path ending with {suf}")

        for marker in REQUIRED_MARKERS:
            if not any(n.startswith(marker) or f"/{marker}" in f"/{n}" for n in names):
                if not any(marker.rstrip("/") in n for n in names):
                    errors.append(f"missing marker tree {marker}")

        hard_docs, soft_docs = load_required_portable_paths(docs_manifest)
        for req in hard_docs:
            if not _has_path(names, req):
                errors.append(f"missing required portable docs path {req}")
        for req in soft_docs:
            if not _has_path(names, req):
                msg = f"missing soft portable docs path {req}"
                errors.append(msg if strict_docs else f"WARNING {msg}")

        # VERSION content
        ver_name = next((n for n in names if n.endswith("VERSION") and n.count("/") <= 1), None)
        if ver_name:
            ver = zf.read(ver_name).decode("utf-8", errors="replace").strip()
            if expect_version and ver != expect_version:
                errors.append(f"VERSION={ver!r} != expected {expect_version!r}")
        else:
            errors.append("VERSION entry not found")

        # RUNTIME_FINGERPRINT (design §3.3): soft for старых zip; hard — в release.yml
        if not has_suffix("RUNTIME_FINGERPRINT"):
            errors.append("WARNING missing RUNTIME_FINGERPRINT (ожидается в full-релизе path-size-v1)")

        # CUDA wheel smell (optional warn)
        cudaish = [n for n in names if "cuda" in n.lower() and n.endswith((".dll", ".so", ".pyd"))]
        if len(cudaish) > 20:
            errors.append(f"WARNING many cuda-named binaries ({len(cudaish)}); prefer CPU torch")

    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    print(f"zip={zip_path.name} size={size} sha256={digest}")
    return errors


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("zip_path", type=Path)
    p.add_argument("--expect-version", default=None)
    p.add_argument("--fail-on-warning", action="store_true")
    p.add_argument(
        "--strict-docs",
        action="store_true",
        help="Treat soft portable-docs paths as hard errors",
    )
    p.add_argument(
        "--docs-manifest",
        type=Path,
        default=None,
        help="Override packaging/required-portable-paths.toml",
    )
    args = p.parse_args(argv)
    errs = verify(
        args.zip_path,
        expect_version=args.expect_version,
        docs_manifest=args.docs_manifest,
        strict_docs=args.strict_docs,
    )
    hard = [e for e in errs if not e.startswith("WARNING")]
    warns = [e for e in errs if e.startswith("WARNING")]
    for w in warns:
        print(w)
    for e in hard:
        print(f"ERROR: {e}")
    if hard:
        return 1
    if warns and args.fail_on_warning:
        return 1
    print("verify_release_zip: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
