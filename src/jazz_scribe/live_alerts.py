"""Live-console alert thresholds for lag / overflow / RSS / drops."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any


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


def thresholds_from_env() -> AlertThresholds:
    def _f(name: str, default: float | None) -> float | None:
        raw = os.environ.get(name)
        if raw is None or raw.strip() == "":
            return default
        try:
            return float(raw)
        except ValueError:
            return default

    def _i(name: str, default: int) -> int:
        raw = os.environ.get(name)
        if raw is None or raw.strip() == "":
            return default
        try:
            return int(raw)
        except ValueError:
            return default

    return AlertThresholds(
        lag_seconds=_f("JAZZ_ALERT_LAG_SECONDS", 8.0) or 8.0,
        overflow_drops=_i("JAZZ_ALERT_OVERFLOW_DROPS", 1),
        lost_audio_seconds=_f("JAZZ_ALERT_LOST_AUDIO_SECONDS", 5.0) or 5.0,
        rss_mb=_f("JAZZ_ALERT_RSS_MB", None),
        rss_growth_mb=_f("JAZZ_ALERT_RSS_GROWTH_MB", 256.0),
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
    lag = metrics.get("max_queue_lag_seconds")
    if isinstance(lag, (int, float)) and lag >= th.lag_seconds:
        out.append(
            Alert(
                code="asr_queue_lag",
                level="warn" if lag < th.lag_seconds * 2 else "critical",
                message=f"очередь ASR отстаёт на {lag:.1f} с (порог {th.lag_seconds:.0f} с)",
            )
        )
    drops = metrics.get("overflow_drop_count")
    if isinstance(drops, int) and drops >= th.overflow_drops:
        out.append(
            Alert(
                code="asr_queue_overflow",
                level="warn",
                message=f"сброшено сегментов: {drops} (порог {th.overflow_drops})",
            )
        )
    lost = metrics.get("lost_audio_seconds")
    if isinstance(lost, (int, float)) and lost >= th.lost_audio_seconds:
        out.append(
            Alert(
                code="audio_loss",
                level="warn",
                message=f"потеряно ~{lost:.1f} с аудио (порог {th.lost_audio_seconds:.0f} с)",
            )
        )
    rss = metrics.get("rss_mb")
    if th.rss_mb is not None and isinstance(rss, (int, float)) and rss >= th.rss_mb:
        out.append(
            Alert(
                code="rss_high",
                level="warn",
                message=f"RSS ≈{rss:.0f} МиБ (порог {th.rss_mb:.0f})",
            )
        )
    if (
        th.rss_growth_mb is not None
        and rss_before_mb is not None
        and isinstance(rss, (int, float))
    ):
        growth = max(0.0, float(rss) - float(rss_before_mb))
        if growth >= th.rss_growth_mb:
            out.append(
                Alert(
                    code="rss_growth",
                    level="warn",
                    message=f"рост RSS ≈{growth:.0f} МиБ (порог {th.rss_growth_mb:.0f})",
                )
            )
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
    raw = os.environ.get("JAZZ_AUTO_DEFER_ASR", "1")
    return str(raw).strip().lower() not in {"0", "false", "no", "off"}
