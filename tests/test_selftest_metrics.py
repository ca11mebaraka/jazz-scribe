"""Latency / loss metric helpers (#77)."""

from __future__ import annotations

from jazz_scribe.selftest.metrics import (
    audio_loss_ratio,
    latency_summary_from_samples,
    metrics_from_dual_join,
)


def test_latency_summary_empty() -> None:
    assert latency_summary_from_samples([]) == {"p50": None, "p95": None}


def test_latency_summary_p50_p95() -> None:
    s = latency_summary_from_samples([100.0, 200.0, 300.0, 400.0, 2000.0])
    assert s["p50"] is not None
    assert s["p95"] is not None
    assert s["p95"] >= s["p50"]


def test_audio_loss_ratio() -> None:
    assert audio_loss_ratio(expected_frames=100, received_frames=95) == 0.05
    assert audio_loss_ratio(expected_frames=0, received_frames=0) == 0.0


def test_metrics_from_dual_join_maps_spike_fields() -> None:
    raw = {
        "metrics": {
            "remoteMaxRms": 0.25,
            "latencyToFirstEnergyMs": 2046,
            "speakerLocalMaxRms": 0.24,
            "remoteTracks": 1,
            "rosterSpeakerSeen": True,
        }
    }
    m = metrics_from_dual_join(raw)
    assert m["remote_max_rms"] == 0.25
    assert m["audio_loss_ratio"] == 0.0
    assert m["latency_to_final_ms"]["p50"] == 2046.0


def test_metrics_zero_rms_is_loss() -> None:
    m = metrics_from_dual_join({"metrics": {"remoteMaxRms": 0.0}})
    assert m["audio_loss_ratio"] == 1.0
