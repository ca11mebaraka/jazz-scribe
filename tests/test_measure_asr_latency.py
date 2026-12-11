"""Unit tests for ASR latency report schema / aggregates / honesty (task #33)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from jazz_scribe.asr.runtime_memory import percentile_nearest_rank
from jazz_scribe.measure_asr_latency import (
    REPORT_SCHEMA_VERSION,
    aggregate_ms,
    build_report,
    confidence_for_segments,
    default_matrix,
    effective_fixture_run_kind,
    honesty_block,
    is_field_measured,
    metric_block,
    render_report_md,
    validate_report,
    write_report,
)


def test_aggregate_ms_matches_nearest_rank() -> None:
    samples = [10.0, 20.0, 30.0, 40.0, 100.0]
    block = aggregate_ms(samples)
    assert block["p50"] == pytest.approx(percentile_nearest_rank(samples, 0.50), abs=0.05)
    assert block["p95"] == pytest.approx(percentile_nearest_rank(samples, 0.95), abs=0.05)
    assert block["max"] == 100.0


def test_aggregate_empty() -> None:
    assert aggregate_ms([]) == {"p50": None, "p95": None, "max": None}


def test_ci_mock_cannot_be_measured() -> None:
    assert (
        is_field_measured(run_kind="ci_mock", field_machine=True, segment_count=50)
        is False
    )


def test_force_mock_and_mock_engine_never_measured(monkeypatch: pytest.MonkeyPatch) -> None:
    """Even --field on win32 must not mark MockAsrEngine / --mock as measured."""
    monkeypatch.setattr(
        "jazz_scribe.measure_asr_latency.sys.platform", "win32", raising=False
    )
    assert (
        is_field_measured(
            run_kind="fixture_offline",
            field_machine=True,
            segment_count=50,
            force_mock=True,
        )
        is False
    )
    assert (
        is_field_measured(
            run_kind="fixture_offline",
            field_machine=True,
            segment_count=50,
            force_mock=False,
            engine_name="mock",
        )
        is False
    )
    assert (
        is_field_measured(
            run_kind="fixture_offline",
            field_machine=True,
            segment_count=50,
            engine_name="mock-ru",
        )
        is False
    )


def test_effective_fixture_run_kind_remaps_unimplemented() -> None:
    assert effective_fixture_run_kind("long_sim") == "fixture_offline"
    assert effective_fixture_run_kind("live_mock") == "fixture_offline"
    assert effective_fixture_run_kind("live_room") == "fixture_offline"
    assert effective_fixture_run_kind("fixture_offline") == "fixture_offline"
    assert effective_fixture_run_kind("ci_mock") == "ci_mock"


def test_validate_rejects_measured_mock_engine() -> None:
    run = {
        "run_id": "x",
        "run_kind": "fixture_offline",
        "profile": "fast",
        "polish": True,
        "window_seconds": 20.0,
        "gigaam_chunk_s": 20.0,
        "segment_count": 2,
        "measured": True,
        "engine": "mock",
        "metrics": metric_block(
            asr_only_ms=[1.0, 2.0],
            polish_ms=[0.1, 0.2],
            asr_plus_polish_ms=[1.1, 2.2],
            utterance_e2e_ms=[1.2, 2.3],
            queue_wait_ms=[0.0, 0.0],
            rtf_asr=[0.1, 0.2],
        ),
    }
    # honesty.field_machine=true alone is not enough if engine is mock
    report = build_report(
        runs=[run],
        honesty={
            "windows_ps51_available": False,
            "field_machine": True,
            "note": "test",
        },
    )
    errs = validate_report(report)
    assert any("mock" in e.lower() for e in errs)


def test_honesty_defaults_not_field() -> None:
    h = honesty_block(field_machine=False)
    assert h["windows_ps51_available"] is False
    assert h["field_machine"] is False
    assert "не" in h["note"].lower() or "план" in h["note"].lower() or "CI" in h["note"]


def test_validate_report_ok_and_rejects_ci_measured() -> None:
    run = {
        "run_id": "x",
        "run_kind": "ci_mock",
        "profile": "fast",
        "polish": True,
        "window_seconds": 20.0,
        "gigaam_chunk_s": 20.0,
        "segment_count": 2,
        "measured": False,
        "metrics": metric_block(
            asr_only_ms=[1.0, 2.0],
            polish_ms=[0.1, 0.2],
            asr_plus_polish_ms=[1.1, 2.2],
            utterance_e2e_ms=[1.2, 2.3],
            queue_wait_ms=[0.0, 0.0],
            rtf_asr=[0.1, 0.2],
        ),
    }
    report = build_report(runs=[run], honesty=honesty_block(field_machine=False))
    assert validate_report(report) == []

    bad = dict(run)
    bad["measured"] = True
    bad_report = build_report(runs=[bad], honesty=honesty_block(field_machine=False))
    errs = validate_report(bad_report)
    assert any("ci_mock" in e or "field_machine" in e for e in errs)


def test_schema_version_is_1() -> None:
    report = build_report(runs=[])
    assert report["schema_version"] == REPORT_SCHEMA_VERSION == 1
    assert report["task"] == "33"
    assert report["issue"] == 55


def test_default_matrix_covers_profiles_polish_chunks() -> None:
    cells = default_matrix()
    profiles = {c.profile for c in cells}
    assert profiles == {"fast", "balanced"}
    assert any(c.polish for c in cells) and any(not c.polish for c in cells)
    chunks = {c.gigaam_chunk_s for c in cells}
    assert {10.0, 20.0, 25.0} <= chunks
    windows = {c.window_seconds for c in cells}
    assert {8.0, 20.0, 30.0} <= windows


def test_confidence_thresholds() -> None:
    assert confidence_for_segments(0) == "none"
    assert confidence_for_segments(5) == "low"
    assert confidence_for_segments(20) == "ok"


def test_render_and_write(tmp_path: Path) -> None:
    run = {
        "run_id": "fast-polish-on-w20-c20",
        "run_kind": "ci_mock",
        "profile": "fast",
        "polish": True,
        "window_seconds": 20.0,
        "gigaam_chunk_s": 20.0,
        "segment_count": 3,
        "confidence": "low",
        "measured": False,
        "metrics": metric_block(
            asr_only_ms=[10.0, 20.0, 30.0],
            polish_ms=[1.0, 1.0, 1.0],
            asr_plus_polish_ms=[11.0, 21.0, 31.0],
            utterance_e2e_ms=[11.0, 21.0, 31.0],
            queue_wait_ms=[0.0, 0.0, 0.0],
            rtf_asr=[0.05, 0.06, 0.07],
        ),
    }
    report = build_report(runs=[run])
    md = render_report_md(report)
    assert "field_machine" in md
    assert "ci_mock" in md
    jp, mp = write_report(tmp_path, report)
    data = json.loads(jp.read_text(encoding="utf-8"))
    assert validate_report(data) == []
    assert mp.is_file()


def _load_measure_script():
    import importlib.util

    root = Path(__file__).resolve().parents[1]
    script = root / "scripts" / "measure_asr_latency_windows.py"
    spec = importlib.util.spec_from_file_location("measure_asr_latency_windows", script)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_script_ci_mock_smoke(tmp_path: Path) -> None:
    mod = _load_measure_script()

    out = tmp_path / "out"
    code = mod.main(
        [
            "--run-kind",
            "ci_mock",
            "--out-dir",
            str(out),
            "--max-segments",
            "2",
            "--profiles",
            "fast",
            "--polish",
            "on",
            "--windows",
            "20",
            "--gigaam-chunks",
            "20",
        ]
    )
    assert code == 0
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert report["honesty"]["field_machine"] is False
    assert report["honesty"]["windows_ps51_available"] is False
    assert all(r["run_kind"] == "ci_mock" for r in report["runs"])
    assert all(r["measured"] is False for r in report["runs"])
    assert report["runs"]
    assert report["runs"][0]["segment_count"] >= 1
    # Numeric aggregates present (mock), but not field
    p50 = report["runs"][0]["metrics"]["asr_only_ms"]["p50"]
    assert p50 is not None
    assert validate_report(report) == []


def test_script_mock_field_never_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """QA blocker: --mock --field on win32 must keep measured=false."""
    monkeypatch.setattr(
        "jazz_scribe.measure_asr_latency.sys.platform", "win32", raising=False
    )
    mod = _load_measure_script()
    out = tmp_path / "out-mock-field"
    code = mod.main(
        [
            "--run-kind",
            "fixture_offline",
            "--mock",
            "--field",
            "--out-dir",
            str(out),
            "--max-segments",
            "2",
            "--profiles",
            "fast",
            "--polish",
            "on",
            "--windows",
            "20",
            "--gigaam-chunks",
            "20",
        ]
    )
    assert code == 0
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert report["honesty"]["field_machine"] is False
    assert all(r["measured"] is False for r in report["runs"])
    assert all(str(r.get("engine", "")).startswith("mock") for r in report["runs"])
    assert validate_report(report) == []


def test_script_long_sim_remaps_to_fixture_offline(tmp_path: Path) -> None:
    mod = _load_measure_script()
    out = tmp_path / "out-long-sim"
    # --mock so CI agents without GigaAM still run; remapping is independent of engine.
    code = mod.main(
        [
            "--run-kind",
            "long_sim",
            "--mock",
            "--out-dir",
            str(out),
            "--max-segments",
            "2",
            "--profiles",
            "fast",
            "--polish",
            "on",
            "--windows",
            "20",
            "--gigaam-chunks",
            "20",
        ]
    )
    assert code == 0
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    # Must not leave long_sim label on fixture cells.
    assert all(r["run_kind"] == "fixture_offline" for r in report["runs"])
    assert "long_sim" not in {r["run_kind"] for r in report["runs"]}
    assert all(r["measured"] is False for r in report["runs"])
    assert validate_report(report) == []


def test_script_live_mock_remaps_to_fixture_offline(tmp_path: Path) -> None:
    mod = _load_measure_script()
    out = tmp_path / "out-live-mock"
    code = mod.main(
        [
            "--run-kind",
            "live_mock",
            "--mock",
            "--out-dir",
            str(out),
            "--max-segments",
            "1",
            "--profiles",
            "fast",
            "--polish",
            "off",
            "--windows",
            "20",
            "--gigaam-chunks",
            "20",
        ]
    )
    assert code == 0
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert all(r["run_kind"] == "fixture_offline" for r in report["runs"])
    assert all(r["measured"] is False for r in report["runs"])
    assert validate_report(report) == []


def test_ps1_has_no_ps51_forbidden_syntax() -> None:
    text = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "measure-asr-latency-windows.ps1"
    ).read_text(encoding="utf-8")
    # Strip comment block so documentation mentioning operators is ignored.
    body = text
    if "<#" in body and "#>" in body:
        start = body.index("<#")
        end = body.index("#>", start) + 2
        body = body[:start] + body[end:]
    assert "??" not in body
    assert "?." not in body
