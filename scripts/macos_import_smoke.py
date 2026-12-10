#!/usr/bin/env python3
"""Import-smoke for macOS ASR stack (CI / package-macos post-install)."""

from __future__ import annotations

import importlib
import sys


REQUIRED = (
    "faster_whisper",
    "ctranslate2",
    "torch",
    "torchaudio",
    "numpy",
    "onnxruntime",
    "onnx",
    "gigaam",
    "av",
    "hydra",
    "omegaconf",
    "sentencepiece",
    "tokenizers",
    "huggingface_hub",
)


def main() -> int:
    lines: list[str] = []
    for name in REQUIRED:
        mod = importlib.import_module(name)
        ver = getattr(mod, "__version__", "ok")
        lines.append(f"{name}={ver}")
        print(lines[-1])
    numpy = importlib.import_module("numpy")
    maj = int(str(numpy.__version__).split(".", 1)[0])
    if maj >= 2:
        print(f"FAIL: numpy {numpy.__version__} incompatible with onnxruntime 1.17.3", file=sys.stderr)
        return 1
    torch = importlib.import_module("torch")
    if "+cpu" in str(getattr(torch, "__version__", "")):
        print("FAIL: torch +cpu build is Windows-only; expected plain PyPI arm64", file=sys.stderr)
        return 1
    print("macos ASR import-smoke OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
