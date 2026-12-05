# Locked / pinned dependency files

| File | Purpose |
|------|---------|
| `ci.txt` | Pinned `pytest` / `ruff` / coverage tooling for CI |
| `portable-asr.txt` | Pinned CPU `torch`/`torchaudio` for Windows portable packaging |
| `../bridge/package-lock.json` | Exact Node bridge tree (`npm ci`) |

Product ASR stacks (`asr-whisper`, `asr-gigaam`) remain optional extras in `pyproject.toml` so portable packaging can install CPU torch from the PyTorch index.

Generate a local freeze after a clean venv:

```bat
python -m venv .venv
.venv\Scripts\activate
python -m pip install -U pip
python -m pip install -r requirements\ci.txt
python -m pip install -e ".[dev]"
python -m pip freeze > requirements\dev-freeze.local.txt
```

`dev-freeze.local.txt` is gitignored (machine-local); do not commit secrets or absolute paths.
