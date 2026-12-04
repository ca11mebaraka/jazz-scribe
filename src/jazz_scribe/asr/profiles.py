"""ASR speed profiles — targets and lag-based downgrade hints (M4)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ProfileSpec:
    name: str
    target_rtf: float
    description: str
    preferred_engine: str


PROFILE_SPECS: dict[str, ProfileSpec] = {
    "fast": ProfileSpec(
        name="fast",
        target_rtf=0.35,
        description="Smaller Whisper / lighter GigaAM CTC; prefer when N speakers overload CPU",
        preferred_engine="faster_whisper",
    ),
    "balanced": ProfileSpec(
        name="balanced",
        target_rtf=0.6,
        description="Default product profile (GigaAM RNNT when installed)",
        preferred_engine="gigaam",
    ),
    "quality": ProfileSpec(
        name="quality",
        target_rtf=0.9,
        description="Best WER within CPU budget; may lag under overlap",
        preferred_engine="gigaam",
    ),
}

_DOWNGRADE_ORDER = ("quality", "balanced", "fast")


def suggest_profile_downgrade(current: str, *, queue_lag_seconds: float) -> str:
    """If segment queue lag is high, step toward a faster profile.

    Thresholds are conservative defaults for M4; operators can override via config later.
    """
    if current not in PROFILE_SPECS:
        return "fast"
    if queue_lag_seconds < 8.0:
        return current
    idx = _DOWNGRADE_ORDER.index(current) if current in _DOWNGRADE_ORDER else 0
    if queue_lag_seconds >= 20.0:
        return "fast"
    if idx < len(_DOWNGRADE_ORDER) - 1:
        return _DOWNGRADE_ORDER[idx + 1]
    return current
