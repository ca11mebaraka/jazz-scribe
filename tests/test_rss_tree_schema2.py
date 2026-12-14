"""run_meta metrics schema 2: p95, tree RSS, JAZZ_RSS_TREE=0 (issue #52 / #29)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr import runtime_memory as mem
from jazz_scribe.asr.runtime_memory import (
    METRICS_SCHEMA_VERSION,
    RssTreeSample,
    descendant_pids,
    env_rss_tree_enabled,
    percentile_nearest_rank,
    sample_rss_tree,
)
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment


def test_percentile_nearest_rank_p95() -> None:
    samples = [float(i) for i in range(1, 101)]  # 1..100
    assert percentile_nearest_rank(samples, 0.95) == pytest.approx(95.0)
    assert percentile_nearest_rank([], 0.95) is None
    assert percentile_nearest_rank([10.0], 0.95) == pytest.approx(10.0)


def test_descendant_pids_bfs() -> None:
    parent = {2: 1, 3: 1, 4: 2, 5: 9}
    assert descendant_pids(1, parent) == {1, 2, 3, 4}
    assert descendant_pids(9, parent) == {9, 5}


def test_env_rss_tree_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JAZZ_RSS_TREE", "0")
    assert env_rss_tree_enabled() is False
    monkeypatch.setenv("JAZZ_RSS_TREE", "1")
    assert env_rss_tree_enabled() is True


def test_sample_rss_tree_disabled_keeps_self_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JAZZ_RSS_TREE", "0")
    with patch.object(mem, "rss_mb", return_value=42.5):
        sample = sample_rss_tree(bridge_root_pids={1234}, tree_enabled=False)
    assert sample.self_mb == pytest.approx(42.5)
    assert sample.bridge_mb is None
    assert sample.tree_mb == pytest.approx(42.5)
    assert "disabled" in sample.probe


def test_sample_rss_tree_disabled_on_darwin(monkeypatch: pytest.MonkeyPatch) -> None:
    """macos-15 CI: darwin early-return must still mark JAZZ_RSS_TREE=0."""
    monkeypatch.setenv("JAZZ_RSS_TREE", "0")
    with patch.object(mem.sys, "platform", "darwin"):
        with patch.object(mem, "rss_mb", return_value=12.0):
            sample = sample_rss_tree(bridge_root_pids={99}, tree_enabled=False)
    assert sample.bridge_mb is None
    assert sample.probe == "self_only_disabled"
    with patch.object(mem.sys, "platform", "darwin"):
        with patch.object(mem, "rss_mb", return_value=12.0):
            on = sample_rss_tree(bridge_root_pids=set(), tree_enabled=True)
    assert on.probe == "self_only"


def test_sample_rss_tree_no_bridge_on_linux() -> None:
    if not sys.platform.startswith("linux"):
        pytest.skip("linux /proc path")
    sample = sample_rss_tree(bridge_root_pids=set(), tree_enabled=True)
    assert sample.self_mb is not None and sample.self_mb > 0
    assert sample.bridge_mb is None
    assert sample.tree_mb == pytest.approx(sample.self_mb, rel=0.05)
    assert sample.probe in {"linux_vmrss_tree_v1", "unavailable"}


def test_metrics_schema2_keys_and_p95(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "schema2-meta")
    store.write_meta({"source": "test", "app_version": "0.0.0"})
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    asr.set_profile("fast")
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=1.0,
        asr_profile="fast",
        segment_mode="fixed",
        async_asr=False,
        max_queued_audio_seconds=120.0,
    )
    pcm = b"\x00\x00" * 16_000
    for _ in range(5):
        pipe._transcribe_and_flush(
            AudioSegment(
                participant_id="p1",
                seq_start=1,
                seq_end=1,
                sample_rate=16_000,
                pcm16_le=pcm,
            )
        )
    pipe.finish()
    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert meta["metrics_schema_version"] == METRICS_SCHEMA_VERSION
    assert isinstance(meta.get("p50_latency_ms"), (int, float))
    assert isinstance(meta.get("p95_latency_ms"), (int, float))
    assert meta["p95_latency_ms"] >= meta["p50_latency_ms"]
    assert meta["max_latency_ms"] >= meta["p95_latency_ms"]
    assert "peak_rss_mb" in meta
    assert meta.get("rss_before_mb") is None or isinstance(meta["rss_before_mb"], (int, float))
    assert meta.get("rss_growth_mb") is None or meta["rss_growth_mb"] >= 0
    assert meta.get("peak_rss_bridge_mb") is None
    assert meta.get("rss_probe")
    assert meta.get("window_seconds") == 1.0
    assert meta.get("max_queued_audio_seconds") == 120.0
    assert meta.get("rss_poll_interval_ms") >= 500


def test_register_child_root_updates_bridge_peak(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = RssTreeSample(
        self_mb=10.0,
        bridge_mb=55.5,
        tree_mb=65.5,
        skipped=0,
        probe="win_working_set_tree_v1",
    )
    monkeypatch.setattr("jazz_scribe.pipeline.sample_rss_tree", lambda **_k: fake)
    store = MeetingStore(tmp_path, "schema2-bridge")
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    pipe = MeetingPipeline(
        store, asr, window_seconds=1.0, segment_mode="fixed", async_asr=False
    )
    pipe.register_child_root(4242)
    with pipe._lock:
        pipe._peak_rss_mb = None
        pipe._peak_rss_bridge_mb = None
        pipe._peak_rss_tree_mb = None
        pipe._rss_tree_mb = None
    pipe._note_rss_sample()
    snap = pipe.metrics_snapshot()
    assert snap["peak_rss_mb"] == pytest.approx(10.0)
    assert snap["peak_rss_bridge_mb"] == pytest.approx(55.5)
    assert snap["peak_rss_tree_mb"] == pytest.approx(65.5)
    assert snap["rss_tree_mb"] == pytest.approx(65.5)
    assert snap["metrics_schema_version"] == 2
    assert snap["rss_probe"] == "win_working_set_tree_v1"


def test_jazz_rss_tree_zero_skips_bridge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("JAZZ_RSS_TREE", "0")
    store = MeetingStore(tmp_path, "schema2-off")
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    pipe = MeetingPipeline(
        store, asr, window_seconds=1.0, segment_mode="fixed", async_asr=False
    )
    pipe.register_child_root(99)
    pipe._note_rss_sample()
    snap = pipe.metrics_snapshot()
    assert snap["peak_rss_bridge_mb"] is None
    assert "disabled" in str(snap.get("rss_probe", ""))


def test_legacy_run_meta_without_schema2_still_readable(tmp_path: Path) -> None:
    """Старые run_meta без metrics_schema_version остаются валидным dict."""
    fixture = (
        Path(__file__).resolve().parent / "fixtures" / "compat_0_1" / "run_meta_v0_1_12.json"
    )
    if not fixture.is_file():
        payload = {"source": "live", "app_version": "0.1.12", "asr": "mock"}
    else:
        payload = json.loads(fixture.read_text(encoding="utf-8"))
    assert "metrics_schema_version" not in payload
    store = MeetingStore(tmp_path, "legacy-meta")
    store.write_meta(payload)
    raw = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert isinstance(raw, dict)
    assert raw.get("app_version")


def test_resolve_max_queued_default_and_env(monkeypatch: pytest.MonkeyPatch) -> None:
    from jazz_scribe.live import (
        DEFAULT_MAX_QUEUED_AUDIO_SECONDS,
        _resolve_max_queued_audio_seconds,
    )

    monkeypatch.delenv("JAZZ_MAX_QUEUED_AUDIO_SECONDS", raising=False)
    assert _resolve_max_queued_audio_seconds(None) == DEFAULT_MAX_QUEUED_AUDIO_SECONDS
    assert _resolve_max_queued_audio_seconds(90.0) == 90.0

    monkeypatch.setenv("JAZZ_MAX_QUEUED_AUDIO_SECONDS", "150")
    assert _resolve_max_queued_audio_seconds(None) == 150.0


def test_resolve_max_queued_rejects_zero_and_negative_cli() -> None:
    import argparse

    from jazz_scribe.live import (
        _resolve_max_queued_audio_seconds,
        parse_cli_max_queued_audio_seconds,
    )

    with pytest.raises(argparse.ArgumentTypeError):
        parse_cli_max_queued_audio_seconds("0")
    with pytest.raises(argparse.ArgumentTypeError):
        parse_cli_max_queued_audio_seconds("-1")
    with pytest.raises(argparse.ArgumentTypeError):
        parse_cli_max_queued_audio_seconds("not-a-number")
    with pytest.raises(ValueError):
        _resolve_max_queued_audio_seconds(0.0)
    with pytest.raises(ValueError):
        _resolve_max_queued_audio_seconds(-5.0)


def test_resolve_max_queued_env_fallback_and_clamp(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from jazz_scribe.live import (
        DEFAULT_MAX_QUEUED_AUDIO_SECONDS,
        MAX_QUEUED_AUDIO_SECONDS_CAP,
        _resolve_max_queued_audio_seconds,
        parse_cli_max_queued_audio_seconds,
    )

    monkeypatch.setenv("JAZZ_MAX_QUEUED_AUDIO_SECONDS", "0")
    assert _resolve_max_queued_audio_seconds(None) == DEFAULT_MAX_QUEUED_AUDIO_SECONDS
    monkeypatch.setenv("JAZZ_MAX_QUEUED_AUDIO_SECONDS", "-3")
    assert _resolve_max_queued_audio_seconds(None) == DEFAULT_MAX_QUEUED_AUDIO_SECONDS
    monkeypatch.setenv("JAZZ_MAX_QUEUED_AUDIO_SECONDS", "not-a-number")
    assert _resolve_max_queued_audio_seconds(None) == DEFAULT_MAX_QUEUED_AUDIO_SECONDS
    monkeypatch.setenv("JAZZ_MAX_QUEUED_AUDIO_SECONDS", "1e12")
    assert _resolve_max_queued_audio_seconds(None) == MAX_QUEUED_AUDIO_SECONDS_CAP
    assert parse_cli_max_queued_audio_seconds("1e12") == MAX_QUEUED_AUDIO_SECONDS_CAP
    err = capsys.readouterr().err
    assert "clamped" in err or "default" in err


def test_chromium_low_memory_default_off(monkeypatch: pytest.MonkeyPatch) -> None:
    from jazz_scribe.asr.runtime_memory import env_chromium_low_memory

    monkeypatch.delenv("JAZZ_CHROMIUM_LOW_MEMORY", raising=False)
    assert env_chromium_low_memory() is False
    monkeypatch.setenv("JAZZ_CHROMIUM_LOW_MEMORY", "0")
    assert env_chromium_low_memory() is False
    monkeypatch.setenv("JAZZ_CHROMIUM_LOW_MEMORY", "1")
    assert env_chromium_low_memory() is True
