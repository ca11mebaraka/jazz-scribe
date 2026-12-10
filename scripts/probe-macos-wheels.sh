#!/usr/bin/env bash
# Verify that pinned macOS arm64 / universal2 wheels exist on PyPI.
# Safe to run on Linux CI hosts (download-only). Does not install into the env.
set -euo pipefail

DEST="${1:-.cache/macos-wheels-probe}"
mkdir -p "$DEST"
PYTHON_VERSION="${PYTHON_VERSION:-312}"

echo "Probing macosx arm64 / universal2 wheels into $DEST"

# --no-deps: host is often Linux; torch metadata still lists CUDA deps for
# Linux markers and would fail resolution even with --platform macosx_*.
# torch / torchaudio / onnxruntime: macosx_11_0_arm64 (ORT resolves universal2)
python3 -m pip download --only-binary=:all: --no-deps \
  --platform macosx_11_0_arm64 \
  --python-version "$PYTHON_VERSION" \
  --implementation cp \
  --abi "cp${PYTHON_VERSION}" \
  --dest "$DEST" \
  "torch==2.5.1" "torchaudio==2.5.1" "onnxruntime==1.17.3"

# av 19.0.2 ships macosx_14_0_arm64 (not 11_0) — probe that tag explicitly.
python3 -m pip download --only-binary=:all: --no-deps \
  --platform macosx_14_0_arm64 \
  --python-version "$PYTHON_VERSION" \
  --implementation cp \
  --abi "cp${PYTHON_VERSION}" \
  --dest "$DEST" \
  "av==19.0.2"

echo "Saved wheels:"
find "$DEST" -maxdepth 1 -name '*.whl' -printf '%p %s\n' | sort | sed -n '1,40p'
