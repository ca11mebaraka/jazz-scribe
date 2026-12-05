"""Download ASR/LLM model packs into models/ per manifest (ADR-0004)."""

from __future__ import annotations

import hashlib
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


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


def fetch_models(
    *,
    profile: str,
    models_dir: Path,
    manifest_path: Path | None = None,
    timeout_s: float = 60.0,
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
        out = models_dir / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        partial = out.with_suffix(out.suffix + ".partial")
        try:
            with urllib.request.urlopen(url, timeout=timeout_s) as resp:  # noqa: S310
                data = resp.read()
        except urllib.error.URLError as exc:
            raise RuntimeError(f"download failed for {url}: {exc}") from exc
        digest = hashlib.sha256(data).hexdigest()
        if digest != expected:
            raise ValueError(
                f"sha256 mismatch for {entry.get('id', rel)}: got {digest}, expected {expected}"
            )
        partial.write_bytes(data)
        partial.replace(out)
        written.append(out)

    dest_manifest = models_dir / "manifest.json"
    dest_manifest.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return written
