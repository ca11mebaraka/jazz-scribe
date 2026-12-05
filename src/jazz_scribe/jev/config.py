"""Jev eval configuration from ``config/evals.toml`` ``[jev]`` section."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]


@dataclass(frozen=True)
class JevConfig:
    """Optional protocol-judge settings. Secrets are never stored here."""

    enabled: bool = False
    api_key_env: str = "TYPESAFE_API_KEY"
    # Selectel AI Gateway OpenAI-compatible base (…/aig/v1).
    base_url: str = "https://api.selectel.ru/aig/v1"
    # Decisions route accepts TypeSafe-native body (state + questions map).
    path: str = "/decisions"
    # Catalog alias; resolves to typesafe/jev-1.14 on Selectel (2026-12-05).
    model: str = "~typesafe/jev-latest"
    timeout_seconds: float = 60.0
    cases_dir: str = "evals/jev"
    uncertain_band: float = 0.05
    # Channel latency budget (ms). Exceeding is a measured signal, not a flake fail.
    latency_tolerance_p95_ms: float = 180_000.0

    @property
    def decisions_url(self) -> str:
        return self.base_url.rstrip("/") + (
            self.path if self.path.startswith("/") else f"/{self.path}"
        )


def default_evals_toml_path() -> Path:
    return Path(__file__).resolve().parents[3] / "config" / "evals.toml"


def load_jev_config(path: Path | None = None) -> JevConfig:
    cfg_path = path if path is not None else default_evals_toml_path()
    if tomllib is None or not cfg_path.is_file():
        return JevConfig()
    data: dict[str, Any] = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
    raw = data.get("jev") or {}
    if not isinstance(raw, dict):
        return JevConfig()
    return JevConfig(
        enabled=bool(raw.get("enabled", False)),
        api_key_env=str(raw.get("api_key_env") or "TYPESAFE_API_KEY"),
        base_url=str(raw.get("base_url") or JevConfig.base_url),
        path=str(raw.get("path") or JevConfig.path),
        model=str(raw.get("model") or JevConfig.model),
        timeout_seconds=float(raw.get("timeout_seconds") or 60.0),
        cases_dir=str(raw.get("cases_dir") or "evals/jev"),
        uncertain_band=float(raw.get("uncertain_band") or 0.05),
        latency_tolerance_p95_ms=float(
            raw.get("latency_tolerance_p95_ms") or JevConfig.latency_tolerance_p95_ms
        ),
    )
