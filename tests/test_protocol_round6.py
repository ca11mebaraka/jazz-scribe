"""Round-6: probe-v2 one-shot, role splits, human-readable render, 3h perf."""

from __future__ import annotations

import json
import tracemalloc
from pathlib import Path
from time import perf_counter

from jazz_scribe.llm import ProtocolBuilder, default_config
from jazz_scribe.llm.golden_score import (
    load_participants,
    load_transcript,
    run_extractive_suite,
)
from jazz_scribe.llm.render import render_protocol_md
from jazz_scribe.llm.suite_metrics import DEFAULT_FLOORS, build_summary_table, check_floors

GOLDEN_ROOT = Path("testdata/protocol/golden")


def test_manifest_v6_roles() -> None:
    manifest = json.loads((GOLDEN_ROOT / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] >= 6
    assert "validation" in manifest["splits"]
    assert "test" in manifest["splits"]
    assert "probe" in manifest["splits"]
    # Round-7+: probe is n3*; burned np* live under dev. pp* still validation.
    probe_ids = manifest["splits"]["probe"]
    assert any(x.startswith("n3") or x.startswith("np") for x in probe_ids) or any(
        x.startswith("np") for x in manifest["splits"]["dev"]
    )
    assert any(x.startswith("pp") for x in manifest["splits"]["validation"])
    assert any(x.startswith("ho") for x in manifest["splits"]["test"])


def test_probe_v2_oneshot_recorded_not_perfect() -> None:
    """Honest anti-overfit: fresh probe must not look 'solved' after sealed measure."""
    suite = run_extractive_suite(golden_dir=GOLDEN_ROOT)
    probe = suite.by_split["probe"]
    assert probe["case_count"] >= 12
    # Deliberately NOT asserting high floors — one-shot gap is the signal.
    assert probe["action_f1"] < 0.95
    assert probe["deadline_accuracy"] is None or probe["deadline_accuracy"] < 0.85


def test_ci_floors_use_validation_not_probe() -> None:
    assert "validation" in DEFAULT_FLOORS
    assert "probe" not in DEFAULT_FLOORS
    assert "test" not in DEFAULT_FLOORS
    assert "heldout" not in DEFAULT_FLOORS
    summary = build_summary_table()
    failed = [r for r in check_floors(summary) if not r.ok]
    assert not failed, failed


def test_human_readable_md_less_water() -> None:
    case_dir = GOLDEN_ROOT / "h14_three_hour_mid_decisions"
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=load_transcript(case_dir),
        participants=load_participants(case_dir),
    )
    md = render_protocol_md(protocol)
    assert "обсуждение без фиксации" not in md.lower()
    assert "статус: open" not in md
    # Compact clock rather than full ISO in action lines when available.
    assert "T12:" not in md or "] — [" not in md  # soft: prefer HH:MM
    assert len(md) < 1800


def test_action_line_prefers_resolved_deadline() -> None:
    case_dir = GOLDEN_ROOT / "h11_deadline_moscow_anchor"
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=load_transcript(case_dir),
        participants=load_participants(case_dir),
    )
    md = render_protocol_md(protocol)
    assert "2026-12-11" in md
    assert "статус: open" not in md


def test_three_hour_extractive_perf_budget() -> None:
    case_dir = GOLDEN_ROOT / "h14_three_hour_mid_decisions"
    lines = load_transcript(case_dir)
    parts = load_participants(case_dir)
    builder = ProtocolBuilder(default_config(provider="none"))

    # Warmup
    builder.build(transcript_lines=lines, participants=parts)

    tracemalloc.start()
    t0 = perf_counter()
    protocol = builder.build(transcript_lines=lines, participants=parts)
    elapsed_ms = (perf_counter() - t0) * 1000
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    peak_mb = peak / (1024 * 1024)

    assert protocol.decisions, "mid decisions must survive"
    assert elapsed_ms < 100.0, f"extractive too slow: {elapsed_ms:.1f} ms"
    assert peak_mb < 32.0, f"extractive peak memory too high: {peak_mb:.1f} MiB"

    # Persist artifact for the report (best-effort).
    out = Path("docs/verification/protocol-perf-3h-round6-2026-12-06.json")
    out.write_text(
        json.dumps(
            {
                "case": case_dir.name,
                "mode": "extractive",
                "transcript_lines": len(lines),
                "elapsed_ms": round(elapsed_ms, 3),
                "peak_mb": round(peak_mb, 3),
                "decisions": len(protocol.decisions),
                "actions": len(protocol.action_items),
                "llm": "skipped_no_local_endpoint",
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
