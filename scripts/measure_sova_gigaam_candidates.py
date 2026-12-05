#!/usr/bin/env python3
"""Measure SOVA / golden ASR candidates for roadmap + default decision.

Writes JSON summary under docs/verification/sova-gigaam-candidates-2026-12-05/.
"""

from __future__ import annotations

import argparse
import json
import resource
import time
from dataclasses import asdict
from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr.polish import PolishOptions
from jazz_scribe.selftest.offline import run_offline_eval

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "verification" / "sova-gigaam-candidates-2026-12-05"


def _rss_mb() -> float:
    # Linux: ru_maxrss is KiB
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def _run_one(
    *,
    name: str,
    corpus_id: str,
    cfg: AsrConfig,
    polish: PolishOptions,
    out_dir: Path,
) -> dict:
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
    row = {
        "name": name,
        "corpus_id": corpus_id,
        "engine": cfg.engine,
        "model": getattr(engine, "model", cfg.model),
        "profile": cfg.profile,
        "vad": cfg.vad,
        "polish": asdict(polish) if hasattr(polish, "__dataclass_fields__") else str(polish),
        "initial_prompt": cfg.initial_prompt,
        "wer": m.get("wer"),
        "cer": m.get("cer"),
        "rtf": m.get("rtf"),
        "audio_seconds": m.get("audio_seconds"),
        "asr_seconds": m.get("asr_seconds"),
        "peak_rss_mb": m.get("peak_rss_mb") or (_rss_mb()),
        "rss_delta_mb": _rss_mb() - rss0,
        "empty_hyp": m.get("empty_hyp"),
        "n": m.get("n") or m.get("utterances"),
        "pass": report.pass_,
        "failed_checks": report.failed_checks,
        "exit_code": code,
        "wall_s": round(wall, 2),
        "report": str(out_dir / "selftest-report.json"),
    }
    (out_dir / "candidate.json").write_text(json.dumps(row, ensure_ascii=False, indent=2) + "\n")
    print(
        f"[{name}] {corpus_id} WER={row['wer']} CER={row['cer']} "
        f"RTF={row['rtf']} RSS={row['peak_rss_mb']} empty={row['empty_hyp']}",
        flush=True,
    )
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", action="append", default=[], help="Run only named candidates")
    ap.add_argument("--skip-sova", action="store_true")
    ap.add_argument("--skip-golden", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    polish_on = PolishOptions(enabled=True)
    polish_off = PolishOptions(enabled=False)

    short_prompt = "Расшифровка русской речи. Пиши дословно."

    sova_candidates: list[tuple[str, AsrConfig, PolishOptions]] = [
        (
            "sova-fw-medium-polish-on",
            AsrConfig(
                engine="faster_whisper",
                profile="balanced",
                model="medium",
                low_memory=True,
                vad="energy",
            ),
            polish_on,
        ),
        (
            "sova-fw-medium-polish-off",
            AsrConfig(
                engine="faster_whisper",
                profile="balanced",
                model="medium",
                low_memory=True,
                vad="energy",
            ),
            polish_off,
        ),
        (
            "sova-fw-turbo",
            AsrConfig(
                engine="faster_whisper",
                profile="balanced",
                model="large-v3-turbo",
                vad="energy",
            ),
            polish_on,
        ),
        (
            "sova-gigaam-v2-rnnt",
            AsrConfig(engine="gigaam", profile="balanced", model="v2_rnnt", vad="energy"),
            polish_on,
        ),
        (
            "sova-gigaam-v2-rnnt-polish-off",
            AsrConfig(engine="gigaam", profile="balanced", model="v2_rnnt", vad="energy"),
            polish_off,
        ),
        (
            "sova-fw-medium-short-prompt",
            AsrConfig(
                engine="faster_whisper",
                profile="balanced",
                model="medium",
                low_memory=True,
                vad="energy",
                initial_prompt=short_prompt,
            ),
            polish_on,
        ),
        (
            "sova-fw-medium-beam1",
            AsrConfig(
                engine="faster_whisper",
                profile="fast",  # beam_size=1
                model="medium",
                low_memory=True,
                vad="energy",
            ),
            polish_on,
        ),
        (
            "sova-fw-medium-silero",
            AsrConfig(
                engine="faster_whisper",
                profile="balanced",
                model="medium",
                low_memory=True,
                vad="silero",
            ),
            polish_on,
        ),
        (
            "sova-gigaam-silero",
            AsrConfig(engine="gigaam", profile="balanced", model="v2_rnnt", vad="silero"),
            polish_on,
        ),
    ]

    golden_candidates: list[tuple[str, str, AsrConfig, PolishOptions]] = []
    for corpus in ("smoke_ru", "meeting_ru", "hard_terms_ru"):
        golden_candidates.append(
            (
                f"golden-{corpus}-gigaam",
                corpus,
                AsrConfig(engine="gigaam", profile="balanced", model="v2_rnnt", vad="energy"),
                polish_on,
            )
        )
        golden_candidates.append(
            (
                f"golden-{corpus}-fw-medium",
                corpus,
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

    rows: list[dict] = []
    only = set(args.only)

    if not args.skip_sova:
        for name, cfg, polish in sova_candidates:
            if only and name not in only:
                continue
            rows.append(
                _run_one(
                    name=name,
                    corpus_id="sova_rudevices",
                    cfg=cfg,
                    polish=polish,
                    out_dir=OUT / name,
                )
            )

    if not args.skip_golden:
        for name, corpus, cfg, polish in golden_candidates:
            if only and name not in only:
                continue
            rows.append(
                _run_one(
                    name=name,
                    corpus_id=corpus,
                    cfg=cfg,
                    polish=polish,
                    out_dir=OUT / name,
                )
            )

    summary = {
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": "Linux cloud agent CPU",
        "rows": rows,
    }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(f"Wrote {OUT / 'summary.json'} ({len(rows)} rows)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
