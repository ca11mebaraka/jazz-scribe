"""Latency and audio-loss helpers for selftest reports (#77)."""

from __future__ import annotations

from typing import Any


def latency_summary_from_samples(samples_ms: list[float]) -> dict[str, float | None]:
    if not samples_ms:
        return {"p50": None, "p95": None}
    ordered = sorted(samples_ms)

    def pct(p: float) -> float:
        if len(ordered) == 1:
            return ordered[0]
        idx = min(len(ordered) - 1, max(0, int(round((p / 100.0) * (len(ordered) - 1)))))
        return ordered[idx]

    return {"p50": round(pct(50), 2), "p95": round(pct(95), 2)}


def audio_loss_ratio(*, expected_frames: int, received_frames: int) -> float:
    if expected_frames <= 0:
        return 0.0 if received_frames <= 0 else 1.0
    missing = max(0, expected_frames - received_frames)
    return missing / expected_frames


def metrics_from_dual_join(raw: dict[str, Any]) -> dict[str, Any]:
    """Map dual-join / spike JSON into selftest metric fields."""
    m = dict(raw.get("metrics") or {})
    remote = float(m.get("remoteMaxRms") or m.get("remote_max_rms") or 0.0)
    latency = m.get("latencyToFirstEnergyMs")
    if latency is None:
        latency = m.get("latency_to_first_energy_ms")
    samples = [float(latency)] if isinstance(latency, (int, float)) else []
    # Spike does not expose frame counts reliably; treat zero remote energy as total loss.
    loss = 1.0 if remote <= 0.01 else 0.0
    return {
        "remote_max_rms": round(remote, 6),
        "audio_loss_ratio": loss,
        "latency_to_first_token_ms": latency_summary_from_samples(samples),
        "latency_to_final_ms": latency_summary_from_samples(samples),
        "speaker_local_max_rms": m.get("speakerLocalMaxRms"),
        "remote_tracks": m.get("remoteTracks"),
        "roster_speaker_seen": m.get("rosterSpeakerSeen"),
    }
