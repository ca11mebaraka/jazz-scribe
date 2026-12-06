"""Download / validate faster-whisper CT2 packs under models/faster-whisper."""

from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

# Mirror faster-whisper.utils._MODELS for short names we ship in profiles.
WHISPER_HF_REPOS: dict[str, str] = {
    "tiny": "Systran/faster-whisper-tiny",
    "base": "Systran/faster-whisper-base",
    "small": "Systran/faster-whisper-small",
    "medium": "Systran/faster-whisper-medium",
    "large-v2": "Systran/faster-whisper-large-v2",
    "large-v3": "Systran/faster-whisper-large-v3",
    "large": "Systran/faster-whisper-large-v3",
    "large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
    "turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
}

# Files required by CTranslate2 / faster-whisper before WhisperModel opens.
_REQUIRED_EXACT = ("model.bin", "config.json", "tokenizer.json")
_VOCAB_GLOB = "vocabulary.*"

# Rough expected sizes for progress messaging (not hard gates).
_MODEL_SIZE_HINT_GB: dict[str, float] = {
    "small": 0.5,
    "medium": 1.5,
    "large-v3-turbo": 1.7,
    "turbo": 1.7,
}


def apply_hf_token_alias() -> None:
    """Treat HF_API_KEY as an alias for HF_TOKEN (never logs values)."""
    if os.environ.get("HF_TOKEN", "").strip():
        return
    alias = os.environ.get("HF_API_KEY", "").strip()
    if alias:
        os.environ["HF_TOKEN"] = alias


def hf_auth_token() -> str | None:
    apply_hf_token_alias()
    token = os.environ.get("HF_TOKEN", "").strip()
    return token or None


def resolve_hf_repo_id(model: str) -> str:
    if "/" in model:
        return model
    repo = WHISPER_HF_REPOS.get(model)
    if repo is None:
        raise ValueError(
            f"Unknown Whisper model {model!r}. Expected one of: "
            f"{', '.join(sorted(WHISPER_HF_REPOS))} or a full HF repo id."
        )
    return repo


def model_local_dir(download_root: Path, model: str) -> Path:
    """Flat local dir: models/faster-whisper/<safe-name>/ (no HF cache layout)."""
    safe = model.replace("/", "--").replace("\\", "--")
    return download_root / safe


def missing_model_files(model_dir: Path) -> list[str]:
    """Return human-readable names of missing/empty required files."""
    missing: list[str] = []
    if not model_dir.is_dir():
        return ["<directory missing>"]
    for name in _REQUIRED_EXACT:
        path = model_dir / name
        if not path.is_file() or path.stat().st_size <= 0:
            missing.append(name)
    vocab = list(model_dir.glob(_VOCAB_GLOB))
    if not any(p.is_file() and p.stat().st_size > 0 for p in vocab):
        missing.append("vocabulary.*")
    return missing


def model_dir_is_complete(model_dir: Path) -> bool:
    return not missing_model_files(model_dir)


def _clear_incomplete_dir(model_dir: Path) -> None:
    if model_dir.exists():
        shutil.rmtree(model_dir, ignore_errors=True)


def _clear_legacy_hf_cache_stubs(download_root: Path, repo_id: str) -> None:
    """Remove incomplete HF hub cache trees left by WhisperModel(download_root=...)."""
    # e.g. models--mobiuslabsgmbh--faster-whisper-large-v3-turbo
    cache_name = "models--" + repo_id.replace("/", "--")
    stub = download_root / cache_name
    if not stub.exists():
        return
    # Drop only if incomplete (no usable snapshot with model.bin).
    bins = list(stub.rglob("model.bin"))
    if bins and all(p.is_file() and p.stat().st_size > 0 for p in bins):
        return
    print(
        f"jazz-scribe: removing incomplete HuggingFace cache stub {stub} "
        "(interrupted download / missing model.bin)...",
        flush=True,
    )
    shutil.rmtree(stub, ignore_errors=True)


def _snapshot_download(repo_id: str, local_dir: Path, *, token: str | None) -> str:
    from huggingface_hub import snapshot_download  # type: ignore

    # local_dir replicates the repo with real files (hub >=0.23; no Windows symlinks).
    # Equivalent to the old local_dir_use_symlinks=False path.
    return snapshot_download(
        repo_id=repo_id,
        local_dir=str(local_dir),
        allow_patterns=[
            "config.json",
            "preprocessor_config.json",
            "model.bin",
            "tokenizer.json",
            "vocabulary.*",
        ],
        token=token,
    )


def ensure_whisper_model_dir(
    model: str,
    download_root: Path,
    *,
    force_redownload: bool = False,
) -> Path:
    """Ensure a complete CT2 model pack exists under download_root; return its path.

    Downloads via ``huggingface_hub.snapshot_download`` into a flat ``local_dir``
    (no Windows symlink cache). Incomplete packs are removed and fetched again.
    """
    apply_hf_token_alias()
    download_root.mkdir(parents=True, exist_ok=True)
    repo_id = resolve_hf_repo_id(model)
    local_dir = model_local_dir(download_root, model)
    token = hf_auth_token()
    size_hint = _MODEL_SIZE_HINT_GB.get(model)

    _clear_legacy_hf_cache_stubs(download_root, repo_id)

    if force_redownload:
        _clear_incomplete_dir(local_dir)
    elif local_dir.exists():
        missing = missing_model_files(local_dir)
        if missing:
            print(
                "jazz-scribe: Whisper model directory is incomplete "
                f"({local_dir}): missing {', '.join(missing)}. "
                "Removing and re-downloading...",
                flush=True,
            )
            _clear_incomplete_dir(local_dir)
        else:
            print(
                f"jazz-scribe: using local Whisper model at {local_dir}",
                flush=True,
            )
            return local_dir

    hint = f" (~{size_hint} GB)" if size_hint else ""
    auth = (
        "with HF token"
        if token
        else "anonymous (set HF_TOKEN or HF_API_KEY in .env if rate-limited)"
    )
    print(
        f"jazz-scribe: downloading {repo_id}{hint} into {local_dir} ({auth})...",
        flush=True,
    )
    local_dir.mkdir(parents=True, exist_ok=True)
    from jazz_scribe.secret_scrub import scrub_text

    last_exc: Exception | None = None
    max_attempts = 5
    for attempt in range(1, max_attempts + 1):
        try:
            _snapshot_download(repo_id, local_dir, token=token)
            last_exc = None
            break
        except Exception as exc:  # noqa: BLE001 — surface network/auth clearly
            last_exc = exc
            # Hub errors sometimes echo the bearer token. Print the scrubbed text only.
            print(
                "jazz-scribe: Whisper download attempt "
                f"{attempt}/{max_attempts} failed: {scrub_text(str(exc))}",
                flush=True,
            )
            if attempt < max_attempts:
                # Keep partial HF files — snapshot_download resumes; clear only if corrupt.
                time.sleep(min(30.0, float(2**attempt)))
    if last_exc is not None:
        safe = scrub_text(str(last_exc))
        raise RuntimeError(
            f"Failed to download Whisper model {repo_id} into {local_dir} "
            f"after {max_attempts} attempts: {safe}\n"
            "Проверьте сеть, место на диске и опциональный HF_TOKEN / HF_API_KEY в .env. "
            f"Или удалите папку и повторите:\n  rmdir /s /q {local_dir}"
        ) from None

    missing = missing_model_files(local_dir)
    if missing:
        raise RuntimeError(
            f"Download finished but model pack is still incomplete at {local_dir}: "
            f"missing {', '.join(missing)}. "
            f"Удалите папку и повторите:\n  rmdir /s /q {local_dir}"
        )
    # Report on-disk size for user confidence.
    total = sum(p.stat().st_size for p in local_dir.rglob("*") if p.is_file())
    print(
        f"jazz-scribe: model pack ready at {local_dir} ({total / (1024**3):.2f} GB on disk)",
        flush=True,
    )
    return local_dir
