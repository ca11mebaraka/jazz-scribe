#!/usr/bin/env python3
"""Windows ASR latency matrix harness (task #33 / issue #55).

Produces ``report.json`` + ``report.md`` (schema_version=1). Does not bump
run_meta to schema 3. CI/mock never marked as field measurements.

Examples::

    PYTHONPATH=src python3 scripts/measure_asr_latency_windows.py \\
      --run-kind ci_mock --out-dir /tmp/asr-lat --max-segments 4

    scripts\\measure-asr-latency-windows.cmd --run-kind fixture_offline --field
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from jazz_scribe.measure_asr_latency import (  # noqa: E402
    build_report,
    collect_fixture_wavs,
    default_matrix,
    detect_host,
    honesty_block,
    pin_threads_optional,
    run_cell_fixture,
    validate_report,
    write_report,
)


def _parse_float_list(raw: str) -> list[float]:
    parts = [p.strip() for p in str(raw or "").split(",") if p.strip()]
    return [float(p) for p in parts]


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="ASR latency matrix → docs/verification report (issue #55)"
    )
    p.add_argument(
        "--run-kind",
        choices=["fixture_offline", "ci_mock", "long_sim", "live_mock", "live_room"],
        default="fixture_offline",
        help="ci_mock forces mock ASR; live_room needs owner .env (optional for close)",
    )
    p.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory for report.json/md",
    )
    p.add_argument(
        "--profiles",
        default="fast,balanced",
        help="Comma profiles (default fast,balanced)",
    )
    p.add_argument(
        "--polish",
        choices=["on", "off", "both"],
        default="both",
    )
    p.add_argument("--windows", default="8,20,30", help="window-seconds list")
    p.add_argument("--gigaam-chunks", default="10,20,25", help="gigaam_chunk_s list")
    p.add_argument(
        "--corpus",
        default="meeting_ru,smoke_ru",
        help="fixture corpus ids under selftest/fixtures/audio",
    )
    p.add_argument("--wav-dir", type=Path, default=None, help="Optional user WAV dir")
    p.add_argument(
        "--max-segments",
        type=int,
        default=None,
        help="Cap segments per cell (CI smoke)",
    )
    p.add_argument(
        "--field",
        action="store_true",
        help="Owner asserts this is the Windows field laptop (measured=yes if Win)",
    )
    p.add_argument(
        "--threads",
        type=int,
        default=None,
        help="Optional OMP/torch thread pin (default: unset, Q5)",
    )
    p.add_argument(
        "--default-matrix",
        action="store_true",
        help="Use built-in default matrix (ignores profile/window filters partially)",
    )
    p.add_argument(
        "--mock",
        action="store_true",
        help="Force MockAsrEngine even for fixture_offline",
    )
    return p.parse_args(argv)


def _filter_matrix(args: argparse.Namespace):
    from jazz_scribe.measure_asr_latency import MatrixCell

    cells = default_matrix()
    profiles = {p.strip() for p in args.profiles.split(",") if p.strip()}
    windows = set(_parse_float_list(args.windows))
    chunks = set(_parse_float_list(args.gigaam_chunks))
    if args.polish == "on":
        polish_vals = {True}
    elif args.polish == "off":
        polish_vals = {False}
    else:
        polish_vals = {True, False}

    out: list[MatrixCell] = []
    for cell in cells:
        if cell.profile not in profiles:
            continue
        if cell.polish not in polish_vals:
            continue
        if cell.window_seconds not in windows:
            continue
        if cell.gigaam_chunk_s not in chunks:
            continue
        out.append(cell)
    seen: set[str] = set()
    unique: list[MatrixCell] = []
    for cell in out:
        if cell.run_id in seen:
            continue
        seen.add(cell.run_id)
        unique.append(cell)
    return unique


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    run_kind = args.run_kind
    force_mock = bool(args.mock) or run_kind == "ci_mock"
    if run_kind in {"long_sim", "live_mock", "live_room"} and not args.field:
        print(
            "note: long_sim/live_* здесь не оркеструются полностью в v1 harness; "
            "используйте fixture_offline/ci_mock для матрицы, live_room — вручную "
            "по runbook (опционально).",
            file=sys.stderr,
        )
        if run_kind == "live_room":
            print(
                "live_room: заполните host/dlp вручную после прогона jazz-scribe live; "
                "этот скрипт в v1 пишет шаблонные ячейки measured=false без комнаты.",
                file=sys.stderr,
            )

    pin_threads_optional(args.threads)
    cells = _filter_matrix(args)
    if not cells:
        print("no matrix cells after filters", file=sys.stderr)
        return 2

    wavs = collect_fixture_wavs(
        corpus_ids=[c.strip() for c in args.corpus.split(",") if c.strip()],
        wav_dir=args.wav_dir,
    )
    if not wavs and not force_mock:
        print("no wav files found; use --mock or --wav-dir", file=sys.stderr)
        return 2
    if force_mock and not wavs:
        # Synthetic short PCM @16kHz so mock still produces segments
        import array

        rate = 16_000
        pcm = array.array("h", [0] * (rate * 2)).tobytes()  # 2s silence
        tmp = Path(args.out_dir or "/tmp") / "_asr_lat_synth.wav"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        import wave

        with wave.open(str(tmp), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(pcm)
        wavs = [tmp]

    field_machine = bool(args.field)
    runs = []
    engine_name = None
    model = None
    for cell in cells:
        result = run_cell_fixture(
            cell,
            wav_paths=wavs,
            run_kind=run_kind if run_kind != "live_room" else "fixture_offline",
            field_machine=field_machine,
            force_mock=force_mock,
            max_segments=args.max_segments,
        )
        if run_kind == "ci_mock":
            result["run_kind"] = "ci_mock"
            result["measured"] = False
        engine_name = result.get("engine") or engine_name
        model = result.get("model") or model
        runs.append(result)

    host = detect_host(asr_engine=engine_name, asr_model=model)
    honesty = honesty_block(
        field_machine=field_machine,
        note=None
        if field_machine
        else (
            "CI/mock или не-field прогон: не выдавать за живые Windows-цифры #55"
            if force_mock or run_kind == "ci_mock"
            else "Калибровка/план без --field на Windows laptop владельца"
        ),
    )
    report = build_report(runs=runs, host=host, honesty=honesty)
    errs = validate_report(report)
    if errs:
        print("report validation failed:", file=sys.stderr)
        for e in errs:
            print(f"  - {e}", file=sys.stderr)
        return 2

    out_dir = args.out_dir
    if out_dir is None:
        day = report["generated_utc"][:10]
        out_dir = _ROOT / "docs" / "verification" / f"windows-asr-latency-{day}"
    json_path, md_path = write_report(out_dir, report)
    print(f"wrote {json_path}")
    print(f"wrote {md_path}")
    print(f"runs={len(runs)} field_machine={honesty['field_machine']} mock={force_mock}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
