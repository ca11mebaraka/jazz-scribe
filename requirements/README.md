# Locked / pinned dependency files

| File | Purpose |
|------|---------|
| `ci.txt` | Pinned `pytest` / `ruff` / coverage tooling for CI |
| `portable-asr.txt` | Human-oriented mirror of **explicit** portable pins (`torch` / `torchaudio` / numpy ABI note) and pointers to constraints + freeze |
| `portable-constraints.txt` | Full `pip -c` freeze for portable Windows (every transitive package from the etalon, `==`) |
| `portable-freeze-0.1.31.txt` | Etalon `pip freeze` from the successful v0.1.31 full portable build (`RUNTIME_FINGERPRINT` `sha256:dcf2082b…`) |
| `macos-constraints.txt` | Apple Silicon hard pins for PBS 3.11 portable/CI (`torch`/`torchaudio` 2.5.1 arm64, `onnxruntime` 1.17.3 universal2, `numpy==1.26.4`, `av==18.1.1`); **not** Windows fingerprint lineage |
| `macos-freeze.txt` | Full macOS `pip freeze` etalon (no path-install `jazz-scribe`); verified on `macos-15` CI job `macos-asr-runtime` |
| `../bridge/package-lock.json` | Exact Node bridge tree (`npm ci`) |

Product ASR stacks (`asr-whisper`, `asr-gigaam`) remain optional extras in `pyproject.toml` so portable packaging can install CPU torch from the PyTorch index.

## `portable-constraints.txt` vs `portable-asr.txt`

- **`portable-asr.txt`** documents what `scripts/package-windows.ps1` installs **explicitly** (CPU `torch`/`torchaudio`, numpy `<2` ABI force) and points at the constraints/freeze files. It is not passed to `pip -r` by the packager.
- **`portable-constraints.txt`** is passed as `pip install … -c` during `[asr-whisper]` and `[asr-gigaam]`. It pins the **entire** transitive set from the freeze etalon so a rebuild does not pick up a new PyPI wheel (the `hf_xet` 1.8.2 incident on 0.1.31).

## Rule: `dist-info/requested`

`pip install pkg==X` marks `pkg` as directly requested: pip writes `<pkg>.dist-info/requested` and extends `<pkg>.dist-info/RECORD`. Both live under `runtime/python` and are counted by `path-size-v1`, so the O4 logic gate reports drift even when the binary is byte-identical.

Therefore:

1. Floating / transitive packages → pin only via **constraints** (`-c`), never `pip install pkg==X`.
2. Packages the script installs **explicitly on purpose** (`torch`, `torchaudio`, `numpy`) → **must not** appear in constraints. If they are constrained earlier, the later explicit step can become a no-op and the `requested` marker disappears (observed on numpy during the 0.1.31 rebuilds).

## How to update pins

1. Build portable **as release** on Windows: `package-windows.ps1` **without** `-SkipGigaAM` (CPU torch from the PyTorch index), same path as `release.yml`.
2. Capture freeze: `runtime\python\python.exe -m pip freeze` → compare with `portable-freeze-0.1.31.txt`.
3. If the set/versions changed **intentionally** (new runtime lineage): replace the freeze etalon, rewrite `portable-constraints.txt` with every freeze package `==` except the explicit set, run `pytest tests/test_portable_runtime_pins.py`, and verify O4 / `RUNTIME_FINGERPRINT` against the previous full zip via `scripts/gate_logic_fingerprint.py`.
4. If the set changed **unintentionally**: do not update the etalon — fix resolution (constraints / install order) so the build matches the shipped lineage.

Generate a local *dev* freeze after a clean venv (machine-local; not the portable etalon):

```bat
python -m venv .venv
.venv\Scripts\activate
python -m pip install -U pip
python -m pip install -r requirements\ci.txt
python -m pip install -e ".[dev]"
python -m pip freeze > requirements\dev-freeze.local.txt
```

`dev-freeze.local.txt` is gitignored; do not commit secrets or absolute paths.
