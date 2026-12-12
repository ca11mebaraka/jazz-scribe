#!/usr/bin/env python3
"""Structural checks for a jazz-scribe portable win-x64 zip (Linux/mac/Windows).

Does not execute Windows python.exe. Use release dry-run on windows-latest for
runtime import/self-check. Exit 0 when composition gates pass.
"""

from __future__ import annotations

import argparse
import hashlib
import zipfile
from pathlib import Path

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


def _norm(name: str) -> str:
    return name.replace("\\", "/")


def verify(zip_path: Path, *, expect_version: str | None = None) -> list[str]:
    errors: list[str] = []
    size = zip_path.stat().st_size
    if size > HARD_MAX:
        errors.append(f"zip size {size} exceeds GitHub hard limit {HARD_MAX}")
    elif size > SOFT_MAX:
        errors.append(f"WARNING soft size gate: {size} > {SOFT_MAX}")

    with zipfile.ZipFile(zip_path) as zf:
        names = [_norm(n) for n in zf.namelist()]
        name_set = set(names)

        # Windows paths are case-insensitive and the embeddable CPython ships
        # vcruntime140.dll in lowercase; compare casefolded so a required name
        # does not fail on spelling alone.
        def has_suffix(suf: str) -> bool:
            low = suf.casefold()
            return any(
                n.casefold() == low or n.casefold().endswith("/" + low) for n in names
            )

        for suf in REQUIRED_SUFFIXES:
            if not has_suffix(suf):
                errors.append(f"missing required path ending with {suf}")

        for marker in REQUIRED_MARKERS:
            if not any(n.startswith(marker) or f"/{marker}" in f"/{n}" for n in names):
                # prefix match
                if not any(marker.rstrip("/") in n for n in names):
                    errors.append(f"missing marker tree {marker}")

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

        _ = name_set  # silence lint

    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    print(f"zip={zip_path.name} size={size} sha256={digest}")
    return errors


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("zip_path", type=Path)
    p.add_argument("--expect-version", default=None)
    p.add_argument("--fail-on-warning", action="store_true")
    args = p.parse_args(argv)
    errs = verify(args.zip_path, expect_version=args.expect_version)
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
