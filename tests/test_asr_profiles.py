"""ASR speed profiles (ADR-0002 / M4)."""

from __future__ import annotations

from jazz_scribe.asr.config import AsrConfig, resolve_model
from jazz_scribe.asr.profiles import PROFILE_SPECS, suggest_profile_downgrade


def test_profile_models_resolve() -> None:
    assert resolve_model(AsrConfig(engine="faster_whisper", profile="fast")) == "small"
    assert resolve_model(AsrConfig(engine="faster_whisper", profile="quality")) == "medium"
    assert resolve_model(AsrConfig(engine="faster_whisper", profile="balanced")) == "medium"
    assert resolve_model(AsrConfig(engine="gigaam", profile="quality")) == "e2e_rnnt"


def test_profile_specs_cover_all() -> None:
    assert set(PROFILE_SPECS) == {"fast", "balanced", "quality"}
    for name, spec in PROFILE_SPECS.items():
        assert spec.name == name
        assert spec.target_rtf > 0


def test_suggest_downgrade_on_lag() -> None:
    assert suggest_profile_downgrade("quality", queue_lag_seconds=0.5) == "quality"
    assert suggest_profile_downgrade("quality", queue_lag_seconds=12.0) == "balanced"
    assert suggest_profile_downgrade("balanced", queue_lag_seconds=30.0) == "fast"
    assert suggest_profile_downgrade("fast", queue_lag_seconds=99.0) == "fast"
