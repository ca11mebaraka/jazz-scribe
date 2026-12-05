"""Live-console alert thresholds for lag / overflow / RSS / drops."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from jazz_scribe.settings import resolve_bool


@dataclass(frozen=True, slots=True)
class AlertThresholds:
    lag_seconds: float = 8.0
    overflow_drops: int = 1
    lost_audio_seconds: float = 5.0
    rss_mb: float | None = None  # None = disabled
    rss_growth_mb: float | None = 256.0


@dataclass(frozen=True, slots=True)
class Alert:
    code: str
    level: str  # warn | critical
    message: str

    def format(self) -> str:
        return f"[{self.level}] {self.code}: {self.message}"


def _env_float(name: str, default: float | None) -> float | None:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def thresholds_from_env() -> AlertThresholds:
    return AlertThresholds(
        lag_seconds=_env_float("JAZZ_ALERT_LAG_SECONDS", 8.0) or 8.0,
        overflow_drops=_env_int("JAZZ_ALERT_OVERFLOW_DROPS", 1),
        lost_audio_seconds=_env_float("JAZZ_ALERT_LOST_AUDIO_SECONDS", 5.0) or 5.0,
        rss_mb=_env_float("JAZZ_ALERT_RSS_MB", None),
        rss_growth_mb=_env_float("JAZZ_ALERT_RSS_GROWTH_MB", 256.0),
    )


def _alert_lag(metrics: dict[str, Any], th: AlertThresholds) -> Alert | None:
    lag = metrics.get("max_queue_lag_seconds")
    if not isinstance(lag, (int, float)) or lag < th.lag_seconds:
        return None
    return Alert(
        code="asr_queue_lag",
        level="warn" if lag < th.lag_seconds * 2 else "critical",
        message=f"очередь ASR отстаёт на {lag:.1f} с (порог {th.lag_seconds:.0f} с)",
    )


def _alert_overflow(metrics: dict[str, Any], th: AlertThresholds) -> Alert | None:
    drops = metrics.get("overflow_drop_count")
    if not isinstance(drops, int) or drops < th.overflow_drops:
        return None
    return Alert(
        code="asr_queue_overflow",
        level="warn",
        message=f"сброшено сегментов: {drops} (порог {th.overflow_drops})",
    )


def _alert_audio_loss(metrics: dict[str, Any], th: AlertThresholds) -> Alert | None:
    lost = metrics.get("lost_audio_seconds")
    if not isinstance(lost, (int, float)) or lost < th.lost_audio_seconds:
        return None
    return Alert(
        code="audio_loss",
        level="warn",
        message=f"потеряно ~{lost:.1f} с аудио (порог {th.lost_audio_seconds:.0f} с)",
    )


def _alert_rss_high(metrics: dict[str, Any], th: AlertThresholds) -> Alert | None:
    rss = metrics.get("rss_mb")
    if th.rss_mb is None or not isinstance(rss, (int, float)) or rss < th.rss_mb:
        return None
    return Alert(
        code="rss_high",
        level="warn",
        message=f"RSS ≈{rss:.0f} МиБ (порог {th.rss_mb:.0f})",
    )


def _alert_rss_growth(
    metrics: dict[str, Any],
    th: AlertThresholds,
    rss_before_mb: float | None,
) -> Alert | None:
    rss = metrics.get("rss_mb")
    if (
        th.rss_growth_mb is None
        or rss_before_mb is None
        or not isinstance(rss, (int, float))
    ):
        return None
    growth = max(0.0, float(rss) - float(rss_before_mb))
    if growth < th.rss_growth_mb:
        return None
    return Alert(
        code="rss_growth",
        level="warn",
        message=f"рост RSS ≈{growth:.0f} МиБ (порог {th.rss_growth_mb:.0f})",
    )


def evaluate_alerts(
    metrics: dict[str, Any],
    *,
    thresholds: AlertThresholds | None = None,
    rss_before_mb: float | None = None,
) -> list[Alert]:
    """Return alerts that fire for the given metrics snapshot."""
    th = thresholds or thresholds_from_env()
    out: list[Alert] = []
    for builder in (
        lambda: _alert_lag(metrics, th),
        lambda: _alert_overflow(metrics, th),
        lambda: _alert_audio_loss(metrics, th),
        lambda: _alert_rss_high(metrics, th),
        lambda: _alert_rss_growth(metrics, th, rss_before_mb),
    ):
        alert = builder()
        if alert is not None:
            out.append(alert)
    return out


# Critical / overload codes that justify deferring live ASR (keep PCM, decode later).
DEFER_LIVE_ASR_CODES = frozenset(
    {
        "asr_queue_lag",
        "asr_queue_overflow",
        "rss_high",
        "rss_growth",
    }
)


def should_defer_live_asr(alerts: list[Alert]) -> bool:
    """True when alerts indicate CPU/queue overload warranting offline-ASR fallback."""
    for alert in alerts:
        if alert.code not in DEFER_LIVE_ASR_CODES:
            continue
        if alert.level == "critical" or alert.code in {
            "asr_queue_overflow",
            "rss_high",
            "rss_growth",
        }:
            return True
        # Lag warn at/above threshold already fires; treat as defer trigger too.
        if alert.code == "asr_queue_lag":
            return True
    return False


def auto_defer_enabled() -> bool:
    resolved = resolve_bool(
        "auto_defer_asr",
        default=True,
        env_key="JAZZ_AUTO_DEFER_ASR",
        toml_path=("alerts", "auto_defer_asr"),
    )
    return bool(resolved.value)
