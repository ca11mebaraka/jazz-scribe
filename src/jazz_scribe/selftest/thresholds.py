"""Pass/fail thresholds for selftest profiles."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]


@dataclass(frozen=True)
class Thresholds:
    max_wer: float = 0.35
    max_cer: float = 0.20
    min_attribution_accuracy: float = 0.95
    # Word-level attribution (share of correctly attributed ref words); defaults to utterance floor.
    min_word_attribution_accuracy: float | None = None
    max_audio_loss_ratio: float = 0.05
    min_remote_max_rms: float = 0.01
    # Latency inform-only in v1 (no fail).
    max_latency_to_final_p95_ms: float | None = None


# Draft from docs/design/selftest-ru.md §7.2, keyed by ASR profile.
DEFAULT_THRESHOLDS: dict[str, Thresholds] = {
    "fast": Thresholds(
        max_wer=0.45,
        max_cer=0.28,
        min_attribution_accuracy=0.90,
        max_audio_loss_ratio=0.08,
    ),
    "balanced": Thresholds(
        max_wer=0.35,
        max_cer=0.20,
        min_attribution_accuracy=0.95,
        max_audio_loss_ratio=0.05,
    ),
    "quality": Thresholds(
        max_wer=0.25,
        max_cer=0.15,
        min_attribution_accuracy=0.98,
        max_audio_loss_ratio=0.02,
    ),
    "smoke": Thresholds(
        max_wer=0.35,
        max_cer=0.20,
        min_attribution_accuracy=0.95,
        max_audio_loss_ratio=0.05,
    ),
    "meeting": Thresholds(
        max_wer=0.25,
        max_cer=0.15,
        min_attribution_accuracy=0.98,
        max_audio_loss_ratio=0.02,
    ),
}


def default_config_path() -> Path:
    """Repo `config/selftest.toml` when running from a source checkout."""
    here = Path(__file__).resolve()
    return here.parents[3] / "config" / "selftest.toml"


def thresholds_for(
    profile: str,
    *,
    config_path: Path | None = None,
) -> Thresholds:
    key = (profile or "balanced").strip().lower()
    table = dict(DEFAULT_THRESHOLDS)
    path = config_path if config_path is not None else default_config_path()
    if path.is_file():
        try:
            table.update(load_thresholds_yaml(path))
        except Exception as exc:  # noqa: BLE001 — fall back to defaults
            import logging

            logging.getLogger("jazz_scribe.selftest").warning(
                "thresholds config load failed path=%s err=%s: %s",
                path,
                type(exc).__name__,
                exc,
            )
    return table.get(key, table.get("balanced", DEFAULT_THRESHOLDS["balanced"]))


def evaluate_thresholds(
    metrics: dict[str, Any],
    thresholds: Thresholds,
    *,
    require_audio: bool = False,
) -> list[str]:
    """Return list of failed check names (empty = pass).

    Explicit ``None`` for wer/cer/attribution means «not measured» (mp3-dir
    transcription without a reference) and is skipped — never treated as 0.
    Missing keys still use fail-closed defaults for corpus mode.
    """
    failed: list[str] = []
    if "wer" in metrics and metrics.get("wer") is None:
        pass
    else:
        wer = float(metrics.get("wer", 1.0))
        if wer > thresholds.max_wer:
            failed.append(f"wer>{thresholds.max_wer} (got {wer:.4f})")
    if "cer" in metrics and metrics.get("cer") is None:
        pass
    else:
        cer = float(metrics.get("cer", 1.0))
        if cer > thresholds.max_cer:
            failed.append(f"cer>{thresholds.max_cer} (got {cer:.4f})")
    if "attribution_accuracy" in metrics and metrics.get("attribution_accuracy") is None:
        pass
    else:
        attr = float(metrics.get("attribution_accuracy", 0.0))
        if attr < thresholds.min_attribution_accuracy:
            failed.append(
                f"attribution_accuracy<{thresholds.min_attribution_accuracy} "
                f"(got {attr:.4f})"
            )
    word_floor = (
        thresholds.min_word_attribution_accuracy
        if thresholds.min_word_attribution_accuracy is not None
        else thresholds.min_attribution_accuracy
    )
    if "word_attribution_accuracy" in metrics:
        wattr_raw = metrics.get("word_attribution_accuracy")
        if wattr_raw is not None:
            wattr = float(wattr_raw)
            if wattr < word_floor:
                failed.append(
                    f"word_attribution_accuracy<{word_floor} (got {wattr:.4f})"
                )
    loss = float(metrics.get("audio_loss_ratio", 0.0) or 0.0)
    if loss > thresholds.max_audio_loss_ratio:
        failed.append(
            f"audio_loss_ratio>{thresholds.max_audio_loss_ratio} (got {loss:.4f})"
        )
    if require_audio:
        rms_raw = metrics.get("remote_max_rms")
        if rms_raw is None:
            failed.append("remote_max_rms missing (audio required)")
        else:
            rms = float(rms_raw)
            if rms < thresholds.min_remote_max_rms:
                failed.append(
                    f"remote_max_rms<{thresholds.min_remote_max_rms} (got {rms:.5f})"
                )
    lat = metrics.get("latency_to_final_ms") or {}
    p95 = lat.get("p95") if isinstance(lat, dict) else None
    if (
        thresholds.max_latency_to_final_p95_ms is not None
        and p95 is not None
        and float(p95) > thresholds.max_latency_to_final_p95_ms
    ):
        failed.append(
            f"latency_to_final_p95_ms>{thresholds.max_latency_to_final_p95_ms} "
            f"(got {float(p95):.1f})"
        )
    return failed


def load_thresholds_yaml(path: Path) -> dict[str, Thresholds]:
    """Optional YAML/TOML override. Prefer YAML if PyYAML present; else TOML."""
    text = path.read_text(encoding="utf-8")
    data: dict[str, Any]
    if path.suffix.lower() in {".toml"}:
        if tomllib is None:
            raise RuntimeError("tomllib unavailable")
        data = tomllib.loads(text)
    else:
        try:
            import yaml  # type: ignore
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "PyYAML required for .yaml thresholds; or use .toml"
            ) from exc
        data = yaml.safe_load(text) or {}
    section = data.get("selftest") or data.get("thresholds") or data
    out = dict(DEFAULT_THRESHOLDS)
    for name, raw in dict(section).items():
        if not isinstance(raw, dict):
            continue
        base = out.get(str(name), DEFAULT_THRESHOLDS["balanced"])
        out[str(name)] = Thresholds(
            max_wer=float(raw.get("max_wer", base.max_wer)),
            max_cer=float(raw.get("max_cer", base.max_cer)),
            min_attribution_accuracy=float(
                raw.get("min_attribution_accuracy", base.min_attribution_accuracy)
            ),
            max_audio_loss_ratio=float(
                raw.get("max_audio_loss_ratio", base.max_audio_loss_ratio)
            ),
            min_remote_max_rms=float(
                raw.get("min_remote_max_rms", base.min_remote_max_rms)
            ),
            max_latency_to_final_p95_ms=(
                None
                if raw.get("max_latency_to_final_p95_ms") in (None, "null")
                else float(raw["max_latency_to_final_p95_ms"])
            ),
        )
    return out
