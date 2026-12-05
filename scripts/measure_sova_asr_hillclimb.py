#!/usr/bin/env python3
"""Night ASR hillclimb on expanded SOVA (one lever at a time) + golden gate.

Writes under docs/verification/sova-asr-hillclimb-2026-12-05/.
Does not change product defaults — only measures and records recommendations.
"""

from __future__ import annotations

import argparse
import json
import resource
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr.polish import PolishOptions
from jazz_scribe.selftest.offline import run_offline_eval

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "verification" / "sova-asr-hillclimb-2026-12-05"


def _rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def _run_one(
    *,
    name: str,
    corpus_id: str,
    cfg: AsrConfig,
    polish: PolishOptions,
    out_dir: Path,
    lever: str,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    rss0 = _rss_mb()
    engine = build_asr_engine(cfg)
    report, code = run_offline_eval(
        corpus_id=corpus_id,
        asr=engine,
        asr_profile=cfg.profile,
        asr_engine_name=cfg.engine,
        tts_provider_name="fixture",
        out_dir=out_dir,
        use_perfect_hyp=False,
        require_audio=corpus_id.startswith("sova"),
        polish=polish,
    )
    wall = time.perf_counter() - t0
    m = report.metrics or {}
    row: dict[str, Any] = {
        "name": name,
        "lever": lever,
        "corpus_id": corpus_id,
        "engine": cfg.engine,
        "model": getattr(engine, "model", cfg.model),
        "profile": cfg.profile,
        "vad": cfg.vad,
        "gigaam_chunk_s": cfg.gigaam_chunk_s,
        "gigaam_chunk_overlap_s": cfg.gigaam_chunk_overlap_s,
        "beam_size": cfg.beam_size,
        "temperature": cfg.temperature,
        "polish": asdict(polish) if hasattr(polish, "__dataclass_fields__") else str(polish),
        "wer": m.get("wer"),
        "cer": m.get("cer"),
        "rtf": m.get("rtf"),
        "audio_seconds": m.get("audio_seconds"),
        "asr_seconds": m.get("asr_seconds"),
        "peak_rss_mb": m.get("peak_rss_mb") or _rss_mb(),
        "rss_delta_mb": round(_rss_mb() - rss0, 1),
        "empty_hyp": m.get("empty_hyp"),
        "n": m.get("n") or m.get("utterances") or len(report.utterances or []),
        "pass": report.pass_,
        "failed_checks": report.failed_checks,
        "exit_code": code,
        "wall_s": round(wall, 2),
        "report": str(out_dir / "selftest-report.json"),
    }
    # empty_hyp count from utterances if metrics omit it
    if row["empty_hyp"] is None:
        row["empty_hyp"] = sum(
            1 for u in (report.utterances or []) if not str(u.get("hyp_text") or "").strip()
        )
    (out_dir / "candidate.json").write_text(
        json.dumps(row, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    # Error taxonomy sidecar
    try:
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "analyze_asr_errors", ROOT / "scripts" / "analyze_asr_errors.py"
        )
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        analysis = mod.analyze_report(
            json.loads((out_dir / "selftest-report.json").read_text(encoding="utf-8"))
        )
        (out_dir / "error-taxonomy.json").write_text(
            json.dumps(analysis, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        row["error_classes"] = analysis.get("class_counts")
    except Exception as exc:  # noqa: BLE001
        row["error_taxonomy_error"] = str(exc)
    print(
        f"[{name}] {corpus_id} WER={row['wer']} CER={row['cer']} "
        f"RTF={row['rtf']} RSS={row['peak_rss_mb']} empty={row['empty_hyp']}",
        flush=True,
    )
    return row


def _candidates() -> list[tuple[str, str, str, AsrConfig, PolishOptions]]:
    """(name, lever, corpus, cfg, polish)."""
    polish_on = PolishOptions(enabled=True)
    polish_off = PolishOptions(enabled=False)
    polish_numbers_only = PolishOptions(enabled=True, glossary=False, numbers=True)
    rows: list[tuple[str, str, str, AsrConfig, PolishOptions]] = []

    # --- baselines ---
    rows.append(
        (
            "sova-gigaam-v2-rnnt-baseline",
            "baseline",
            "sova_rudevices",
            AsrConfig(engine="gigaam", profile="balanced", model="v2_rnnt", vad="energy"),
            polish_on,
        )
    )
    rows.append(
        (
            "sova-gigaam-v2-ctc",
            "gigaam_variant",
            "sova_rudevices",
            AsrConfig(engine="gigaam", profile="fast", model="v2_ctc", vad="energy"),
            polish_on,
        )
    )
    rows.append(
        (
            "sova-fw-medium-baseline",
            "whisper_baseline",
            "sova_rudevices",
            AsrConfig(
                engine="faster_whisper",
                profile="balanced",
                model="medium",
                low_memory=True,
                vad="energy",
            ),
            polish_on,
        )
    )

    # --- GigaAM levers (one at a time vs baseline defaults) ---
    rows.append(
        (
            "sova-gigaam-chunk25-overlap2",
            "gigaam_chunk_overlap",
            "sova_rudevices",
            AsrConfig(
                engine="gigaam",
                profile="balanced",
                model="v2_rnnt",
                vad="energy",
                gigaam_chunk_s=25.0,
                gigaam_chunk_overlap_s=2.0,
            ),
            polish_on,
        )
    )
    rows.append(
        (
            "sova-gigaam-chunk25-overlap5",
            "gigaam_chunk_overlap",
            "sova_rudevices",
            AsrConfig(
                engine="gigaam",
                profile="balanced",
                model="v2_rnnt",
                vad="energy",
                gigaam_chunk_s=25.0,
                gigaam_chunk_overlap_s=5.0,
            ),
            polish_on,
        )
    )
    rows.append(
        (
            "sova-gigaam-silero",
            "vad",
            "sova_rudevices",
            AsrConfig(engine="gigaam", profile="balanced", model="v2_rnnt", vad="silero"),
            polish_on,
        )
    )
    rows.append(
        (
            "sova-gigaam-polish-off",
            "polish",
            "sova_rudevices",
            AsrConfig(engine="gigaam", profile="balanced", model="v2_rnnt", vad="energy"),
            polish_off,
        )
    )
    rows.append(
        (
            "sova-gigaam-polish-numbers-only",
            "polish_numbers",
            "sova_rudevices",
            AsrConfig(engine="gigaam", profile="balanced", model="v2_rnnt", vad="energy"),
            polish_numbers_only,
        )
    )

    # --- Whisper fallback levers ---
    rows.append(
        (
            "sova-fw-medium-beam1",
            "whisper_beam",
            "sova_rudevices",
            AsrConfig(
                engine="faster_whisper",
                profile="balanced",
                model="medium",
                low_memory=True,
                vad="energy",
                beam_size=1,
            ),
            polish_on,
        )
    )
    rows.append(
        (
            "sova-fw-medium-beam5",
            "whisper_beam",
            "sova_rudevices",
            AsrConfig(
                engine="faster_whisper",
                profile="balanced",
                model="medium",
                low_memory=True,
                vad="energy",
                beam_size=5,
            ),
            polish_on,
        )
    )
    rows.append(
        (
            "sova-fw-medium-temp02",
            "whisper_temperature",
            "sova_rudevices",
            AsrConfig(
                engine="faster_whisper",
                profile="balanced",
                model="medium",
                low_memory=True,
                vad="energy",
                temperature=0.2,
            ),
            polish_on,
        )
    )
    rows.append(
        (
            "sova-fw-medium-silero",
            "vad",
            "sova_rudevices",
            AsrConfig(
                engine="faster_whisper",
                profile="balanced",
                model="medium",
                low_memory=True,
                vad="silero",
            ),
            polish_on,
        )
    )

    # --- Golden T0–T2 gate for any default-touching candidate ---
    for corpus in ("smoke_ru", "meeting_ru", "hard_terms_ru"):
        rows.append(
            (
                f"golden-{corpus}-gigaam-baseline",
                "golden_gate",
                corpus,
                AsrConfig(engine="gigaam", profile="balanced", model="v2_rnnt", vad="energy"),
                polish_on,
            )
        )
        rows.append(
            (
                f"golden-{corpus}-gigaam-chunk25-overlap2",
                "golden_gate_chunk",
                corpus,
                AsrConfig(
                    engine="gigaam",
                    profile="balanced",
                    model="v2_rnnt",
                    vad="energy",
                    gigaam_chunk_s=25.0,
                    gigaam_chunk_overlap_s=2.0,
                ),
                polish_on,
            )
        )
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", action="append", default=[])
    ap.add_argument("--lever", action="append", default=[], help="Filter by lever name")
    ap.add_argument("--skip-golden", action="store_true")
    ap.add_argument("--skip-sova", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    only = set(args.only)
    levers = set(args.lever)
    rows: list[dict[str, Any]] = []
    for name, lever, corpus, cfg, polish in _candidates():
        if only and name not in only:
            continue
        if levers and lever not in levers:
            continue
        if args.skip_golden and corpus != "sova_rudevices":
            continue
        if args.skip_sova and corpus == "sova_rudevices":
            continue
        rows.append(
            _run_one(
                name=name,
                corpus_id=corpus,
                cfg=cfg,
                polish=polish,
                out_dir=OUT / name,
                lever=lever,
            )
        )
        # Merge with any prior summary so interrupted/batched runs accumulate.
        summary_path = OUT / "summary.json"
        prior: list[dict[str, Any]] = []
        if summary_path.is_file():
            try:
                prior = list(json.loads(summary_path.read_text(encoding="utf-8")).get("rows") or [])
            except json.JSONDecodeError:
                prior = []
        by_name = {str(r.get("name")): r for r in prior}
        for r in rows:
            by_name[str(r["name"])] = r
        merged = list(by_name.values())
        summary = {
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "host": "Linux cloud agent CPU",
            "sova_n": 160,
            "rows": merged,
        }
        summary_path.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    print(f"Wrote {OUT / 'summary.json'} ({len(merged) if rows else 0} rows)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
