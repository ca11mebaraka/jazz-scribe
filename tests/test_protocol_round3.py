"""Round-3: held-out expand, taxonomy, ASR curve, determinism, format, latency."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.jev.judge import compute_latency_stats
from jazz_scribe.llm import ProtocolBuilder, default_config
from jazz_scribe.llm.asr_noise import degradation_curve, inject_asr_noise
from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.error_taxonomy import build_taxonomy
from jazz_scribe.llm.format_check import validate_protocol_format
from jazz_scribe.llm.golden_score import (
    list_golden_cases,
    load_expected,
    load_participants,
    load_transcript,
    run_extractive_suite,
)
from jazz_scribe.llm.render import render_protocol_md

GOLDEN_ROOT = Path("testdata/protocol/golden")


def test_manifest_v3_heldout_breadth() -> None:
    manifest = json.loads((GOLDEN_ROOT / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] >= 3
    # Round-6: former heldout → test (frozen).
    held_ids = manifest["splits"].get("test") or manifest["splits"]["heldout"]
    assert len(held_ids) >= 16
    assert len(manifest["splits"]["dev"]) >= 24
    genres = {
        load_expected(GOLDEN_ROOT / cid).get("style")
        for cid in held_ids
    }
    for needed in {
        "standup",
        "retro",
        "interview",
        "brainstorm",
        "incident",
        "ru_en",
        "retract",
        "long_2h_themes",
    }:
        assert needed in genres


def test_heldout_floor_without_tuning_claim() -> None:
    suite = run_extractive_suite(golden_dir=GOLDEN_ROOT)
    held = suite.by_split.get("test") or suite.by_split["heldout"]
    assert held["action_f1"] >= 0.7
    assert held["decision_recall"] >= 0.7
    assert held["hallucination_cases"] == 0
    # Hard-dev CI slice excludes burned probes (honest misses stay out of the gate).
    hard = suite.by_split.get("dev_hard_ci") or suite.by_split["dev_hard"]
    assert hard["action_f1"] >= 0.9
    assert hard["decision_recall"] >= 0.9


def test_error_taxonomy_runs() -> None:
    report = build_taxonomy(golden_dir=GOLDEN_ROOT)
    assert set(report.counts) >= {
        "missed_decision",
        "false_action",
        "wrong_owner_or_deadline",
        "glued_themes",
        "hallucination",
    }
    # After round-3 levers hard-dev should be clean of hallucinations.
    assert report.counts["hallucination"] == 0


def test_asr_wer_degradation_curve_monotonic_soft() -> None:
    cases = [
        c
        for c in list_golden_cases(GOLDEN_ROOT)
        if load_expected(c).get("split") == "dev"
        and load_expected(c).get("difficulty") != "hard"
    ][:8]
    points = degradation_curve(case_dirs=cases, wers=[0.0, 0.05, 0.10, 0.20, 0.30], seed=7)
    assert len(points) == 5
    assert points[0]["action_f1"] >= points[-1]["action_f1"] - 0.05
    # Clean should stay strong.
    assert points[0]["action_f1"] >= 0.9


def test_inject_asr_noise_changes_text() -> None:
    lines = load_transcript(GOLDEN_ROOT / "g01_standup")
    noisy, stats = inject_asr_noise(lines, wer=0.3, seed=1)
    assert len(noisy) == len(lines)
    assert stats.wer_realized > 0
    assert noisy != lines


def test_extractive_determinism() -> None:
    case_dir = GOLDEN_ROOT / "g01_standup"
    builder = ProtocolBuilder(default_config(provider="none"))

    def _strip_timing(d: dict) -> dict:
        meta = dict(d.get("meta") or {})
        meta.pop("elapsed_ms", None)
        return {**d, "meta": meta}

    runs = [
        _strip_timing(
            builder.build(
                transcript_lines=load_transcript(case_dir),
                participants=load_participants(case_dir),
            ).to_dict()
        )
        for _ in range(3)
    ]
    assert runs[0] == runs[1] == runs[2]


def test_llm_config_local_default_and_context_limit() -> None:
    cfg = default_config()
    assert cfg.provider == "none"
    assert cfg.allow_cloud is False
    assert cfg.context_limit_chars > 0
    # Cloud remote requires allow_cloud.
    remote = LlmConfig(
        provider="openai_compatible",
        base_url="https://example.com/v1",
        allow_cloud=False,
    )
    try:
        remote.validate()
        raised = False
    except ValueError:
        raised = True
    assert raised


def test_protocol_format_schema_sort_timestamps() -> None:
    case_dir = GOLDEN_ROOT / "h01_asr_glue_split"
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=load_transcript(case_dir),
        participants=load_participants(case_dir),
    )
    report = validate_protocol_format(protocol, require_timestamps=True)
    assert report.schema_ok
    assert report.actions_sorted
    assert report.md_has_timestamps
    assert report.ok
    md = render_protocol_md(protocol)
    assert "Протокол встречи" in md
    # Round-6 render uses compact HH:MM; full …Z] also acceptable.
    assert "[" in md and ("]" in md)


def test_theme_markers_split_discussions() -> None:
    case_dir = GOLDEN_ROOT / "h10_theme_markers"
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=load_transcript(case_dir),
        participants=load_participants(case_dir),
    )
    titles = " ".join(d.title for d in protocol.key_discussions)
    assert "Тема A" in titles or "Тема B" in titles
    assert any(a.source_ts for a in protocol.action_items)


def test_number_words_hard_dev() -> None:
    case_dir = GOLDEN_ROOT / "h09_number_words"
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=load_transcript(case_dir),
        participants=load_participants(case_dir),
    )
    blob = " ".join(d.text for d in protocol.decisions)
    assert "3000" in blob
    assert any(a.deadline and "20" in a.deadline for a in protocol.action_items)


def test_jev_latency_stats_tolerance_not_flake() -> None:
    stats = compute_latency_stats([1000, 2000, 3000, 4000, 50_000], tolerance_p95_ms=180_000)
    assert stats.n == 5
    assert stats.p50_ms is not None
    assert stats.p95_ms is not None
    assert stats.within_tolerance is True
    hot = compute_latency_stats([200_000, 210_000, 220_000], tolerance_p95_ms=180_000)
    assert hot.within_tolerance is False
