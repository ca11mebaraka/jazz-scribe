"""ASR speed profiles (ADR-0002 / M4)."""

from __future__ import annotations

from jazz_scribe.asr.config import (
    MODEL_RAM_MB,
    AsrConfig,
    estimate_profile_disk_mb,
    resolve_model,
    select_whisper_model,
)
from jazz_scribe.asr.profiles import PROFILE_SPECS, suggest_profile_downgrade


def test_profile_models_resolve() -> None:
    assert resolve_model(AsrConfig(engine="faster_whisper", profile="fast")) == "small"
    assert resolve_model(AsrConfig(engine="faster_whisper", profile="balanced")) == "medium"
    assert resolve_model(AsrConfig(engine="faster_whisper", profile="quality")) == "large-v3-turbo"
    assert resolve_model(AsrConfig(engine="gigaam", profile="fast")) == "v2_ctc"
    assert resolve_model(AsrConfig(engine="gigaam", profile="balanced")) == "v2_rnnt"
    assert resolve_model(AsrConfig(engine="gigaam", profile="quality")) == "v2_rnnt"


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


def test_turbo_ram_estimate_near_5gb() -> None:
    assert MODEL_RAM_MB["large-v3-turbo"] >= 5000
    assert MODEL_RAM_MB["large-v3-turbo"] <= 5500
    assert estimate_profile_disk_mb("balanced") >= estimate_profile_disk_mb("fast")


def test_low_memory_flag_falls_back_from_medium_and_turbo() -> None:
    chosen, reason = select_whisper_model(
        AsrConfig(engine="faster_whisper", profile="balanced", low_memory=True),
        available_ram_mb=16_000,
    )
    assert chosen == "small"
    assert "low_memory" in reason

    chosen_q, reason_q = select_whisper_model(
        AsrConfig(engine="faster_whisper", profile="quality", low_memory=True),
        available_ram_mb=16_000,
    )
    assert chosen_q == "medium"
    assert "low_memory" in reason_q


def test_insufficient_ram_falls_back_to_medium_then_small() -> None:
    chosen, reason = select_whisper_model(
        AsrConfig(engine="faster_whisper", profile="quality"),
        available_ram_mb=5100,
    )
    assert chosen == "medium"
    assert "ram" in reason.lower() or "fallback" in reason.lower()

    chosen_small, reason_small = select_whisper_model(
        AsrConfig(engine="faster_whisper", profile="quality"),
        available_ram_mb=2000,
    )
    assert chosen_small == "small"
    assert reason_small


def test_explicit_model_override_skips_ram_fallback() -> None:
    chosen, reason = select_whisper_model(
        AsrConfig(engine="faster_whisper", profile="balanced", model="large-v3-turbo"),
        available_ram_mb=1000,
    )
    assert chosen == "large-v3-turbo"
    assert reason == "explicit"
