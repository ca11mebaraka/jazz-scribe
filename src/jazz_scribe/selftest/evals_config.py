"""Load eval-loop tier defaults from config/evals.toml."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]


@dataclass(frozen=True)
class TierDefaults:
    max_wer: float
    max_cer: float
    description: str = ""


@dataclass(frozen=True)
class EvalsConfig:
    promote_after_n: int = 3
    default_asr_profile: str = "balanced"
    tiers: dict[int, TierDefaults] | None = None

    def tier(self, n: int) -> TierDefaults:
        table = self.tiers or {}
        if n in table:
            return table[n]
        # Sensible fallback if config missing a tier.
        return TierDefaults(max_wer=0.40, max_cer=0.25, description="")


def default_evals_config_path() -> Path:
    here = Path(__file__).resolve()
    return here.parents[3] / "config" / "evals.toml"


def load_evals_config(path: Path | None = None) -> EvalsConfig:
    cfg_path = path if path is not None else default_evals_config_path()
    if tomllib is None or not cfg_path.is_file():
        return EvalsConfig(
            tiers={
                0: TierDefaults(0.35, 0.20, "clean short"),
                1: TierDefaults(0.30, 0.18, "numbers/names/dates"),
                2: TierDefaults(0.45, 0.28, "it/jazz/abbr"),
                3: TierDefaults(0.45, 0.28, "fast/long"),
                4: TierDefaults(0.40, 0.25, "two_spk"),
                5: TierDefaults(0.55, 0.35, "real speech (external)"),
            }
        )
    data: dict[str, Any] = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
    tiers_raw = data.get("tier") or {}
    tiers: dict[int, TierDefaults] = {}
    for key, raw in dict(tiers_raw).items():
        if not isinstance(raw, dict):
            continue
        tiers[int(key)] = TierDefaults(
            max_wer=float(raw.get("max_wer", 0.40)),
            max_cer=float(raw.get("max_cer", 0.25)),
            description=str(raw.get("description") or ""),
        )
    return EvalsConfig(
        promote_after_n=int(data.get("promote_after_n") or 3),
        default_asr_profile=str(data.get("default_asr_profile") or "balanced"),
        tiers=tiers,
    )


def thresholds_for_corpus_utterance(
    corpus_tier: int,
    *,
    utterance_max_wer: float | None,
    utterance_max_cer: float | None,
    corpus_max_wer: float | None,
    corpus_max_cer: float | None,
    config: EvalsConfig | None = None,
) -> tuple[float, float]:
    """Utterance → corpus → tier defaults from evals.toml."""
    cfg = config or load_evals_config()
    td = cfg.tier(int(corpus_tier))
    wer = (
        utterance_max_wer
        if utterance_max_wer is not None
        else corpus_max_wer
        if corpus_max_wer is not None
        else td.max_wer
    )
    cer = (
        utterance_max_cer
        if utterance_max_cer is not None
        else corpus_max_cer
        if corpus_max_cer is not None
        else td.max_cer
    )
    return float(wer), float(cer)
