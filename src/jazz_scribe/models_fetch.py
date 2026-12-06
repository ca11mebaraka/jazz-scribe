"""Download ASR/LLM model packs into models/ per manifest (ADR-0004)."""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


def default_manifest_path(app_home: Path | None = None) -> Path:
    home = app_home or Path(os.environ.get("JAZZ_SCRIBE_HOME", Path.cwd()))
    candidates = [
        home / "models" / "manifest.json",
        home / "packaging" / "models.manifest.json",
        Path(__file__).resolve().parents[2] / "packaging" / "models.manifest.json",
    ]
    for path in candidates:
        if path.is_file():
            return path
    return candidates[0]


def load_manifest(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "profiles" not in data:
        raise ValueError(f"invalid model manifest: {path}")
    return data


def profile_size_hint(manifest: dict[str, Any], profile: str) -> str:
    """Human-readable disk/RAM hint for a profile (from manifest estimates)."""
    disk = (manifest.get("disk_estimates_mb") or {}).get(profile)
    ram = (manifest.get("ram_estimates_mb") or {}).get(profile)
    model = (manifest.get("whisper_models") or {}).get(profile)
    parts: list[str] = []
    if model:
        parts.append(f"model={model}")
    if disk is not None:
        parts.append(f"disk~{disk} MB")
    if ram is not None:
        parts.append(f"RAM~{ram} MB")
    return ", ".join(parts)


def _require_safe_download_url(url: str) -> str:
    """Allow HTTPS anywhere; HTTP only on loopback (local fixtures / CI)."""
    parsed = urlparse(str(url or "").strip())
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    if scheme == "https":
        return url
    if scheme == "http" and host in {"127.0.0.1", "localhost", "::1"}:
        return url
    raise ValueError(
        f"model download URL must be https (or http://127.0.0.1 for fixtures): {url!r}"
    )


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Re-check scheme/host on every redirect hop (no cleartext remote downgrade)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        _require_safe_download_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _urlopen(req: urllib.request.Request, *, timeout_s: float):
    opener = urllib.request.build_opener(_SafeRedirectHandler)
    return opener.open(req, timeout=timeout_s)


def _download_with_retries(
    url: str,
    partial: Path,
    *,
    timeout_s: float,
    max_attempts: int = 5,
    chunk_size: int = 1024 * 256,
) -> bytes:
    """Stream download to ``partial`` with retries and HTTP Range resume."""
    url = _require_safe_download_url(url)
    last_err: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            existing = partial.stat().st_size if partial.is_file() else 0
            headers: dict[str, str] = {"User-Agent": "jazz-scribe-models-fetch"}
            if existing > 0:
                headers["Range"] = f"bytes={existing}-"
            req = urllib.request.Request(url, headers=headers, method="GET")
            with _urlopen(req, timeout_s=timeout_s) as resp:  # noqa: S310
                final_url = getattr(resp, "geturl", lambda: url)()
                _require_safe_download_url(final_url)
                status = getattr(resp, "status", None) or resp.getcode()
                # Server ignored Range → restart from scratch.
                if existing > 0 and int(status) == 200:
                    partial.unlink(missing_ok=True)
                    existing = 0
                    mode = "wb"
                else:
                    mode = "ab" if existing > 0 else "wb"
                hasher = hashlib.sha256()
                if existing > 0 and partial.is_file():
                    hasher.update(partial.read_bytes())
                with partial.open(mode) as out:
                    while True:
                        chunk = resp.read(chunk_size)
                        if not chunk:
                            break
                        out.write(chunk)
                        hasher.update(chunk)
                return hasher.digest()
        except ValueError:
            # Unsafe URL / redirect — do not retry.
            raise
        except urllib.error.HTTPError as exc:
            # Permanent client errors — do not retry.
            if int(exc.code) in {400, 401, 403, 404, 410}:
                raise RuntimeError(
                    f"download failed for {url}: HTTP {exc.code}. "
                    "Проверьте URL в manifest и доступ к сети."
                ) from exc
            last_err = exc
            print(
                f"jazz-scribe: download retry {attempt}/{max_attempts} for {url}: HTTP {exc.code}",
                flush=True,
            )
            time.sleep(min(30.0, float(2**attempt)))
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = exc
            msg = str(getattr(exc, "reason", None) or exc)
            print(
                f"jazz-scribe: download retry {attempt}/{max_attempts} for {url}: {msg}",
                flush=True,
            )
            time.sleep(min(30.0, float(2**attempt)))
    raise RuntimeError(
        f"download failed for {url} after {max_attempts} attempts: {last_err}. "
        "Проверьте сеть, прокси и место на диске; можно повторить --fetch-models "
        "(докачка продолжит .partial)."
    )


def _safe_model_path(models_dir: Path, rel: str) -> Path:
    """Resolve ``rel`` under ``models_dir``; reject absolute / ``.`` / ``..`` escapes.

    Paths that resolve to ``models_dir`` itself (e.g. ``.``) are rejected: a later
    ``with_suffix('.partial')`` would otherwise write a sibling outside the root.
    """
    raw = str(rel or "").strip()
    if not raw or raw.startswith(("/", "\\")) or (len(raw) >= 2 and raw[1] == ":"):
        raise ValueError(f"unsafe model path (absolute): {rel!r}")
    # Reject empty / current / parent segments before join (Windows + POSIX).
    parts = raw.replace("\\", "/").split("/")
    if any(p in {"", ".", ".."} for p in parts):
        raise ValueError(f"unsafe model path (dot or empty segment): {rel!r}")
    root = models_dir.resolve()
    out = (models_dir / raw).resolve()
    try:
        rel_out = out.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"unsafe model path (escapes models_dir): {rel!r}") from exc
    if rel_out == Path("."):
        raise ValueError(f"unsafe model path (models_dir itself): {rel!r}")
    return out


def fetch_models(
    *,
    profile: str,
    models_dir: Path,
    manifest_path: Path | None = None,
    timeout_s: float = 120.0,
    max_attempts: int = 5,
) -> list[Path]:
    manifest_path = manifest_path or default_manifest_path(models_dir.parent)
    manifest = load_manifest(manifest_path)
    entries = (manifest.get("profiles") or {}).get(profile)
    if entries is None:
        known = ", ".join(sorted((manifest.get("profiles") or {}).keys()))
        raise ValueError(f"unknown model profile {profile!r}; known: {known}")
    if not entries:
        # Empty profile = metadata-only (weights via optional pack / external cache).
        models_dir.mkdir(parents=True, exist_ok=True)
        dest_manifest = models_dir / "manifest.json"
        dest_manifest.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        hint = profile_size_hint(manifest, profile)
        marker = models_dir / f".profile-{profile}.txt"
        marker.write_text(
            (
                f"profile={profile}\n"
                f"{hint}\n"
                "Weights are fetched by the ASR engine download_root on first use, "
                "or place an offline pack under models/.\n"
            ),
            encoding="utf-8",
        )
        return []

    models_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for entry in entries:
        rel = entry["path"]
        url = entry["url"]
        expected = str(entry["sha256"]).lower()
        out = _safe_model_path(models_dir, rel)
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.is_file():
            digest = hashlib.sha256(out.read_bytes()).hexdigest()
            if digest == expected:
                written.append(out)
                continue
            out.unlink(missing_ok=True)
        partial = out.with_suffix(out.suffix + ".partial")
        digest_bytes = _download_with_retries(
            url,
            partial,
            timeout_s=timeout_s,
            max_attempts=max_attempts,
        )
        digest = digest_bytes.hex()
        if digest != expected:
            partial.unlink(missing_ok=True)
            raise ValueError(
                f"sha256 mismatch for {entry.get('id', rel)}: got {digest}, expected {expected}"
            )
        partial.replace(out)
        written.append(out)

    dest_manifest = models_dir / "manifest.json"
    dest_manifest.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return written
