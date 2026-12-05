"""Single source of truth for operator settings resolution.

Priority (highest wins):
1. Explicit CLI / function kwargs
2. Process environment (including keys loaded from ``.env``)
3. Optional TOML file (``config/jazz-scribe.toml`` or ``JAZZ_SCRIBE_CONFIG``)
4. Built-in defaults

Never logs secret values — only key names / presence.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_LOG = logging.getLogger("jazz_scribe.settings")

# Optional tomllib (3.11+)
try:
    import tomllib
except ImportError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]


DEFAULT_CONFIG_REL = Path("config") / "jazz-scribe.toml"


@dataclass(frozen=True, slots=True)
class ResolvedSetting:
    key: str
    value: Any
    source: str  # cli | env | toml | default


def _read_toml(path: Path) -> dict[str, Any]:
    if tomllib is None or not path.is_file():
        return {}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        # Keep resolution resilient; callers never see secret values here.
        _LOG.warning(
            "config toml unreadable path=%s err=%s: %s",
            path,
            type(exc).__name__,
            exc,
        )
        return {}
    return data if isinstance(data, dict) else {}


def discover_toml_path(
    *,
    app_home: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> Path | None:
    env = environ if environ is not None else os.environ
    override = (env.get("JAZZ_SCRIBE_CONFIG") or "").strip()
    if override:
        p = Path(override).expanduser()
        return p if p.is_file() else None
    if app_home is not None:
        cand = app_home / DEFAULT_CONFIG_REL
        if cand.is_file():
            return cand
    cwd = Path.cwd() / DEFAULT_CONFIG_REL
    return cwd if cwd.is_file() else None


def resolve_str(
    key: str,
    *,
    default: str,
    cli: str | None = None,
    env_key: str | None = None,
    toml_path: tuple[str, ...] | None = None,
    app_home: Path | None = None,
    environ: Mapping[str, str] | None = None,
    toml_data: Mapping[str, Any] | None = None,
) -> ResolvedSetting:
    """Resolve a string setting using the documented priority order."""
    if cli is not None:
        return ResolvedSetting(key=key, value=cli, source="cli")

    env = environ if environ is not None else os.environ
    ek = env_key or key
    if ek in env and str(env.get(ek, "")).strip() != "":
        return ResolvedSetting(key=key, value=str(env[ek]), source="env")

    data = toml_data
    if data is None:
        path = discover_toml_path(app_home=app_home, environ=env)
        data = _read_toml(path) if path else {}
    if toml_path:
        cur: Any = data
        for part in toml_path:
            if not isinstance(cur, Mapping) or part not in cur:
                cur = None
                break
            cur = cur[part]
        if cur is not None and str(cur).strip() != "":
            return ResolvedSetting(key=key, value=str(cur), source="toml")

    return ResolvedSetting(key=key, value=default, source="default")


def resolve_bool(
    key: str,
    *,
    default: bool,
    cli: bool | None = None,
    env_key: str | None = None,
    toml_path: tuple[str, ...] | None = None,
    app_home: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> ResolvedSetting:
    if cli is not None:
        return ResolvedSetting(key=key, value=bool(cli), source="cli")
    env = environ if environ is not None else os.environ
    ek = env_key or key
    raw = env.get(ek)
    if raw is not None and str(raw).strip() != "":
        val = str(raw).strip().lower() in {"1", "true", "yes", "on"}
        return ResolvedSetting(key=key, value=val, source="env")
    path = discover_toml_path(app_home=app_home, environ=env)
    data = _read_toml(path) if path else {}
    if toml_path:
        cur: Any = data
        for part in toml_path:
            if not isinstance(cur, Mapping) or part not in cur:
                cur = None
                break
            cur = cur[part]
        if isinstance(cur, bool):
            return ResolvedSetting(key=key, value=cur, source="toml")
        if isinstance(cur, (int, str)) and str(cur).strip() != "":
            val = str(cur).strip().lower() in {"1", "true", "yes", "on"}
            return ResolvedSetting(key=key, value=val, source="toml")
    return ResolvedSetting(key=key, value=default, source="default")


def log_level(
    *,
    cli: str | None = None,
    environ: Mapping[str, str] | None = None,
    app_home: Path | None = None,
) -> ResolvedSetting:
    """``JAZZ_LOG_LEVEL`` / ``[logging].level`` / default INFO."""
    return resolve_str(
        "log_level",
        default="INFO",
        cli=cli,
        env_key="JAZZ_LOG_LEVEL",
        toml_path=("logging", "level"),
        app_home=app_home,
        environ=environ,
    )
