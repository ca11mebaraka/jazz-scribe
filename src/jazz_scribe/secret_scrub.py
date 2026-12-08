"""Scrub secrets from logs, reports, exceptions, argv, and crash artifacts."""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

_SECRET_ENV_KEYS = (
    "JAZZ_SDK_KEY",
    "JAZZ_ROOM_PASSWORD",
    "JAZZ_ROOM_PSW",
    "TYPESAFE_API_KEY",
    "HF_TOKEN",
    "HF_API_KEY",
)

_KEY_HINT = re.compile(
    r"(?i)(password|passwd|pwd|token|sdk[_-]?key|authorization|api[_-]?key|secret|psw)"
)
_ASSIGNMENT = re.compile(
    r"(?i)\b(JAZZ_SDK_KEY|JAZZ_ROOM_PASSWORD|JAZZ_ROOM_PSW|TYPESAFE_API_KEY|"
    r"password|passwd|pwd|token|sdkKey|sdk_key|api[_-]?key|secret|authorization)"
    r"\s*[=:]\s*([^\s,;\"']+)"
)
_URL_PSW = re.compile(r"(?i)([?&]psw=)([^&\s]+)")


def _known_secret_values() -> list[str]:
    values: list[str] = []
    for key in _SECRET_ENV_KEYS:
        raw = os.environ.get(key)
        if raw and len(raw) >= 4:
            values.append(raw)
    return values


def scrub_text(text: str, *, placeholder: str = "***") -> str:
    """Redact secret values and secret-looking assignments from free text."""
    if not text:
        return text
    out = str(text)
    for secret in _known_secret_values():
        if secret and secret in out:
            out = out.replace(secret, placeholder)
    out = _ASSIGNMENT.sub(lambda m: f"{m.group(1)}={placeholder}", out)
    out = _URL_PSW.sub(rf"\1{placeholder}", out)
    return out


def scrub_argv(argv: Iterable[str] | None = None) -> list[str]:
    """Return argv with secret-looking values redacted (never log raw argv)."""
    raw = list(argv) if argv is not None else list(sys.argv)
    cleaned: list[str] = []
    hide_next = False
    for arg in raw:
        if hide_next:
            cleaned.append("***")
            hide_next = False
            continue
        lower = arg.lower()
        if lower in {
            "--password",
            "--token",
            "--sdk-key",
            "--room-password",
            "--room-url",
        }:
            cleaned.append(arg)
            hide_next = True
            continue
        if (
            lower.startswith("--password=")
            or lower.startswith("--token=")
            or lower.startswith("--room-url=")
        ):
            key = arg.split("=", 1)[0]
            cleaned.append(f"{key}=***")
            continue
        cleaned.append(scrub_text(arg))
    return cleaned


def scrub_exception(exc: BaseException) -> str:
    """Safe exception string for logs / crash dumps."""
    return scrub_text(f"{type(exc).__name__}: {exc}")


def scrub_mapping(obj: Any) -> Any:
    """Recursively drop/redact secret-like keys (reports, IPC detail)."""
    if isinstance(obj, list):
        return [scrub_mapping(x) for x in obj]
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            key = str(k).lower().replace("-", "_")
            if _KEY_HINT.search(key):
                out[f"{k}_present"] = bool(v)
                if isinstance(v, str):
                    out[f"{k}_length"] = len(v)
                continue
            if isinstance(v, str):
                out[k] = scrub_text(v)
            else:
                out[k] = scrub_mapping(v)
        return out
    if isinstance(obj, str):
        return scrub_text(obj)
    return obj


def scan_artifacts_for_secrets(
    root: Path,
    *,
    secrets: Iterable[str] | None = None,
    globs: tuple[str, ...] = ("*.log", "*.json", "*.jsonl", "*.md", "*.txt", "*.dmp"),
) -> list[str]:
    """Return relative paths of artifacts that still contain secret values."""
    root = Path(root)
    needles = [s for s in (secrets if secrets is not None else _known_secret_values()) if s]
    if not needles:
        # Synthetic canary for unit tests when env has no secrets.
        return []
    hits: list[str] = []
    for pattern in globs:
        for path in root.rglob(pattern):
            if not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if any(n in text for n in needles):
                hits.append(str(path.relative_to(root)))
    return sorted(hits)


def sanitize_meeting_title(value: str, *, max_len: int = 120) -> str:
    """Sanitize meeting display/folder titles (path-safe, no controls)."""
    from jazz_scribe.session_id import sanitize_meeting_folder_name

    cleaned = "".join(ch for ch in (value or "") if ch >= " " and ch != "\x7f")
    # Neutralize path traversal before folder sanitize (``..`` / separators).
    cleaned = cleaned.replace("..", "-")
    cleaned = cleaned.replace("/", "-").replace("\\", "-")
    return sanitize_meeting_folder_name(cleaned, max_len=max_len)
