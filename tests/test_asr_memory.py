"""RAM awareness for large-v3-turbo (~5 GB)."""

from __future__ import annotations

from jazz_scribe.asr.config import AsrConfig, warn_high_memory_model
from jazz_scribe.asr.memory import available_ram_mb, recommend_fallback_model


def test_available_ram_mb_returns_positive_or_none() -> None:
    value = available_ram_mb()
    assert value is None or value > 0


def test_recommend_fallback_order() -> None:
    # turbo needs ~5200 + headroom; ~5100 free → medium; 2000 free → small
    assert recommend_fallback_model("large-v3-turbo", available_ram_mb=5100) == "medium"
    assert recommend_fallback_model("large-v3-turbo", available_ram_mb=1800) == "small"
    assert recommend_fallback_model("medium", available_ram_mb=1800) == "small"
    assert recommend_fallback_model("small", available_ram_mb=500) == "small"


def test_warn_high_memory_model_mentions_5gb(capsys) -> None:
    warn_high_memory_model("large-v3-turbo")
    err = capsys.readouterr().err
    assert "5" in err
    assert "large-v3-turbo" in err
    warn_high_memory_model("small")
    assert capsys.readouterr().err == ""


def test_config_low_memory_flag_default_false() -> None:
    assert AsrConfig().low_memory is False
