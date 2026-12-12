"""ASR latency matrix harness for issue #55 / task #33 (report.json schema 1).

Does **not** bump ``run_meta`` to schema 3. Aggregates L1–L5 from instrumented
``asr_chunk`` events and/or direct engine timing. CI/mock runs are never marked
as Windows field measurements.
"""

from __future__ import annotations

import json
import os
import platform
import statistics
import sys
import time
import wave
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jazz_scribe import __version__
from jazz_scribe.asr.runtime_memory import percentile_nearest_rank

REPORT_SCHEMA_VERSION = 1
TASK_ID = "33"
ISSUE_ID = 55

RUN_KINDS = frozenset(
    {"fixture_offline", "long_sim", "live_mock", "live_room", "ci_mock"}
)


def utc_now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def aggregate_ms(samples: list[float]) -> dict[str, float | None]:
    """p50 / p95 / max via nearest-rank (same as run_meta schema 2)."""
    if not samples:
        return {"p50": None, "p95": None, "max": None}
    return {
        "p50": _round1(percentile_nearest_rank(samples, 0.50)),
        "p95": _round1(percentile_nearest_rank(samples, 0.95)),
        "max": _round1(max(samples)),
    }


def aggregate_rtf(samples: list[float]) -> float | None:
    if not samples:
        return None
    return round(float(statistics.median(samples)), 3)


def _round1(value: float | None) -> float | None:
    if value is None:
        return None
    return round(float(value), 1)


def metric_block(
    *,
    asr_only_ms: list[float],
    polish_ms: list[float],
    asr_plus_polish_ms: list[float],
    utterance_e2e_ms: list[float],
    queue_wait_ms: list[float],
    rtf_asr: list[float],
    run_meta_mirror: dict[str, Any] | None = None,
) -> dict[str, Any]:
    asr_block = aggregate_ms(asr_only_ms)
    asr_block["median_rtf"] = aggregate_rtf(rtf_asr)
    return {
        "asr_only_ms": asr_block,
        "polish_ms": aggregate_ms(polish_ms),
        "asr_plus_polish_ms": aggregate_ms(asr_plus_polish_ms),
        "utterance_e2e_ms": aggregate_ms(utterance_e2e_ms),
        "queue_wait_ms": aggregate_ms(queue_wait_ms),
        "run_meta_mirror": run_meta_mirror
        or {
            "metrics_schema_version": 2,
            "median_rtf": None,
            "p50_latency_ms": None,
            "p95_latency_ms": None,
            "max_latency_ms": None,
        },
    }


def detect_host(*, asr_engine: str | None = None, asr_model: str | None = None) -> dict[str, Any]:
    ram_gb: float | None = None
    try:
        if hasattr(os, "sysconf"):
            pages = os.sysconf("SC_PHYS_PAGES")
            page = os.sysconf("SC_PAGE_SIZE")
            if isinstance(pages, int) and isinstance(page, int) and pages > 0:
                ram_gb = round((pages * page) / (1024**3), 1)
    except (ValueError, OSError, AttributeError):
        ram_gb = None
    return {
        "os": platform.platform(),
        "cpu": platform.processor() or None,
        "ram_gb": ram_gb,
        "portable_version": __version__,
        "asr_engine": asr_engine,
        "asr_model": asr_model,
        "dlp_present": None,
        "python": sys.version.split()[0],
        "platform_system": platform.system(),
    }


def honesty_block(*, field_machine: bool, note: str | None = None) -> dict[str, Any]:
    on_windows = sys.platform.startswith("win")
    return {
        "windows_ps51_available": False,  # agent/CI never claims PS 5.1 verified
        "field_machine": bool(field_machine) and on_windows,
        "note": note
        or (
            "План/шаблон или CI/mock: цифры не являются живыми замерами "
            "reference Windows laptop владельца"
            if not (field_machine and on_windows)
            else "Прогон на Windows-хосте владельца (field)"
        ),
    }


def engine_is_mock(engine_name: str | None) -> bool:
    """True for MockAsrEngine and factory mock-* names."""
    if engine_name is None:
        return False
    return str(engine_name).lower().startswith("mock")


def effective_fixture_run_kind(run_kind: str) -> str:
    """v1 harness only runs fixture/ci_mock cells — remap unimplemented kinds."""
    if run_kind in {"long_sim", "live_mock", "live_room"}:
        return "fixture_offline"
    return run_kind


def is_field_measured(
    *,
    run_kind: str,
    field_machine: bool,
    segment_count: int,
    force_mock: bool = False,
    engine_name: str | None = None,
) -> bool:
    """Field measured=yes only on Windows field host with real ASR.

    Never true for ci_mock, --mock / force_mock, or MockAsrEngine (even with
    --field on win32). Synthetic/mock must not be filed as live Windows numbers.
    """
    if force_mock or run_kind == "ci_mock":
        return False
    if engine_is_mock(engine_name):
        return False
    if segment_count <= 0:
        return False
    return bool(field_machine) and sys.platform.startswith("win")


def confidence_for_segments(segment_count: int) -> str:
    if segment_count >= 20:
        return "ok"
    if segment_count > 0:
        return "low"
    return "none"


@dataclass(frozen=True, slots=True)
class MatrixCell:
    run_id: str
    profile: str
    polish: bool
    window_seconds: float
    gigaam_chunk_s: float


def default_matrix() -> list[MatrixCell]:
    """fast|balanced × polish on/off × chunk; plus window sweep for balanced."""
    cells: list[MatrixCell] = []
    for profile in ("fast", "balanced"):
        for polish in (True, False):
            for chunk in (10.0, 20.0, 25.0):
                cells.append(
                    MatrixCell(
                        run_id=f"{profile}-polish-{'on' if polish else 'off'}-w20-c{int(chunk)}",
                        profile=profile,
                        polish=polish,
                        window_seconds=20.0,
                        gigaam_chunk_s=chunk,
                    )
                )
    for window in (8.0, 30.0):
        cells.append(
            MatrixCell(
                run_id=f"balanced-polish-on-w{int(window)}-c20",
                profile="balanced",
                polish=True,
                window_seconds=window,
                gigaam_chunk_s=20.0,
            )
        )
    return cells


def empty_metrics() -> dict[str, Any]:
    return metric_block(
        asr_only_ms=[],
        polish_ms=[],
        asr_plus_polish_ms=[],
        utterance_e2e_ms=[],
        queue_wait_ms=[],
        rtf_asr=[],
    )


def build_report(
    *,
    runs: list[dict[str, Any]],
    host: dict[str, Any] | None = None,
    honesty: dict[str, Any] | None = None,
    generated_utc: str | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "task": TASK_ID,
        "issue": ISSUE_ID,
        "generated_utc": generated_utc or utc_now_iso(),
        "honesty": honesty or honesty_block(field_machine=False),
        "host": host or detect_host(),
        "runs": list(runs),
    }


def validate_report(data: dict[str, Any]) -> list[str]:
    """Return list of validation errors (empty = OK)."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["report must be an object"]
    if data.get("schema_version") != REPORT_SCHEMA_VERSION:
        errors.append(f"schema_version must be {REPORT_SCHEMA_VERSION}")
    if str(data.get("task")) != TASK_ID:
        errors.append("task must be '33'")
    if int(data.get("issue") or 0) != ISSUE_ID:
        errors.append("issue must be 55")
    honesty = data.get("honesty")
    if not isinstance(honesty, dict):
        errors.append("honesty object required")
    else:
        for key in ("windows_ps51_available", "field_machine", "note"):
            if key not in honesty:
                errors.append(f"honesty.{key} required")
    host = data.get("host")
    if not isinstance(host, dict):
        errors.append("host object required")
    runs = data.get("runs")
    if not isinstance(runs, list):
        errors.append("runs must be a list")
        return errors
    for i, run in enumerate(runs):
        if not isinstance(run, dict):
            errors.append(f"runs[{i}] must be object")
            continue
        kind = run.get("run_kind")
        if kind not in RUN_KINDS:
            errors.append(f"runs[{i}].run_kind invalid: {kind!r}")
        if "measured" not in run:
            errors.append(f"runs[{i}].measured required")
        if kind == "ci_mock" and run.get("measured") is True:
            errors.append(f"runs[{i}]: ci_mock must have measured=false")
        if run.get("measured") is True and engine_is_mock(run.get("engine")):
            errors.append(
                f"runs[{i}]: measured=true with mock engine "
                f"{run.get('engine')!r} (нельзя выдавать mock за field)"
            )
        if honesty and honesty.get("field_machine") is False and run.get("measured") is True:
            # Allow only if explicitly inconsistent — flag it.
            errors.append(
                f"runs[{i}]: measured=true while honesty.field_machine=false "
                "(нельзя выдавать CI/план за field)"
            )
        metrics = run.get("metrics")
        if not isinstance(metrics, dict):
            errors.append(f"runs[{i}].metrics required")
            continue
        for key in (
            "asr_only_ms",
            "polish_ms",
            "asr_plus_polish_ms",
            "utterance_e2e_ms",
            "queue_wait_ms",
        ):
            if key not in metrics:
                errors.append(f"runs[{i}].metrics.{key} required")
    return errors


def render_report_md(report: dict[str, Any]) -> str:
    honesty = report.get("honesty") or {}
    host = report.get("host") or {}
    lines = [
        f"# ASR latency report (task {report.get('task')}, issue #{report.get('issue')})",
        "",
        f"generated_utc: `{report.get('generated_utc')}`  ",
        f"schema_version: `{report.get('schema_version')}`",
        "",
        "## Честность",
        "",
        f"- `windows_ps51_available`: **{honesty.get('windows_ps51_available')}**",
        f"- `field_machine`: **{honesty.get('field_machine')}**",
        f"- note: {honesty.get('note')}",
        "",
        "## Host",
        "",
        f"- os: `{host.get('os')}`",
        f"- cpu: `{host.get('cpu')}`",
        f"- ram_gb: `{host.get('ram_gb')}`",
        f"- portable_version: `{host.get('portable_version')}`",
        f"- asr_engine / model: `{host.get('asr_engine')}` / `{host.get('asr_model')}`",
        f"- dlp_present: `{host.get('dlp_present')}`",
        "",
        "## Матрица прогонов",
        "",
        "| run_id | run_kind | profile | polish | window | chunk | segs | measured | "
        "p95 asr_only_ms | p95 e2e_ms | median rtf_asr | confidence |",
        "|--------|----------|---------|--------|--------|-------|------|----------|"
        "----------------|-----------|----------------|------------|",
    ]
    for run in report.get("runs") or []:
        m = (run.get("metrics") or {}).get("asr_only_ms") or {}
        e2e = (run.get("metrics") or {}).get("utterance_e2e_ms") or {}
        conf = run.get("confidence") or confidence_for_segments(int(run.get("segment_count") or 0))
        lines.append(
            "| {run_id} | {kind} | {profile} | {polish} | {window} | {chunk} | {segs} | "
            "**{measured}** | {p95a} | {p95e} | {rtf} | {conf} |".format(
                run_id=run.get("run_id"),
                kind=run.get("run_kind"),
                profile=run.get("profile"),
                polish=run.get("polish"),
                window=run.get("window_seconds"),
                chunk=run.get("gigaam_chunk_s"),
                segs=run.get("segment_count"),
                measured=run.get("measured"),
                p95a=m.get("p95"),
                p95e=e2e.get("p95"),
                rtf=m.get("median_rtf"),
                conf=conf,
            )
        )
    lines.extend(
        [
            "",
            "## Измерено на Windows (field)",
            "",
            "Строки с `measured=yes` и `honesty.field_machine=true`. "
            "Остальное — калибровка / CI / план.",
            "",
            "## План / требует прогона на машине владельца",
            "",
            "См. `docs/runbook/asr-latency-windows-ru.md`. "
            "`live_room` опционален по допущению Q2 до ответа владельца; "
            "закрытие issue #55 — только после реальных field-цифр.",
            "",
        ]
    )
    return "\n".join(lines) + "\n"


def load_wav_pcm16(path: Path) -> tuple[bytes, int]:
    with wave.open(str(path), "rb") as wf:
        rate = wf.getframerate()
        nch = wf.getnchannels()
        sw = wf.getsampwidth()
        frames = wf.readframes(wf.getnframes())
    if sw != 2:
        raise ValueError(f"need 16-bit PCM wav: {path}")
    if nch == 1:
        return frames, rate
    import array

    samples = array.array("h")
    samples.frombytes(frames)
    mono = array.array("h")
    for i in range(0, len(samples), nch):
        mono.append(int(sum(samples[i : i + nch]) / nch))
    return mono.tobytes(), rate


def split_pcm_windows(
    pcm: bytes, sample_rate: int, window_seconds: float
) -> list[bytes]:
    """Split PCM into fixed windows (last short chunk kept if ≥0.2s)."""
    bytes_per_sec = sample_rate * 2
    win = max(1, int(float(window_seconds) * bytes_per_sec))
    # align to sample
    win = win - (win % 2)
    chunks: list[bytes] = []
    for i in range(0, len(pcm), win):
        part = pcm[i : i + win]
        if len(part) < int(0.2 * bytes_per_sec):
            continue
        chunks.append(part)
    if not chunks and pcm:
        chunks.append(pcm)
    return chunks


def collect_fixture_wavs(
    *,
    corpus_ids: list[str],
    fixtures_root: Path | None = None,
    wav_dir: Path | None = None,
) -> list[Path]:
    paths: list[Path] = []
    if wav_dir is not None:
        root = Path(wav_dir)
        paths.extend(sorted(root.rglob("*.wav")))
        return paths
    root = fixtures_root or (
        Path(__file__).resolve().parent / "selftest" / "fixtures" / "audio"
    )
    for corpus in corpus_ids:
        cdir = root / corpus
        if cdir.is_dir():
            paths.extend(sorted(cdir.glob("*.wav")))
    return paths


def time_segment_on_engine(
    *,
    engine: Any,
    polish_enabled: bool,
    pcm: bytes,
    sample_rate: int,
    participant_id: str = "bench",
    seq: int = 0,
    simulate_queue_wait_ms: float = 0.0,
) -> dict[str, float]:
    """Direct L1/L2/L4/L5 timing without MeetingPipeline (harness path)."""
    from jazz_scribe.asr.polish import PolishOptions, polish_asr_text
    from jazz_scribe.segmenter import AudioSegment

    enqueued_at = time.monotonic()
    if simulate_queue_wait_ms > 0:
        time.sleep(simulate_queue_wait_ms / 1000.0)
    segment = AudioSegment(participant_id, seq, seq + 1, sample_rate, pcm)
    audio_seconds = len(pcm) / (2 * max(1, sample_rate))
    t0 = time.monotonic()
    raw = (engine.transcribe(segment) or "").strip()
    t1 = time.monotonic()
    polished = polish_asr_text(
        raw, options=PolishOptions(enabled=bool(polish_enabled))
    ).strip()
    t2 = time.monotonic()
    del polished  # text not needed for timing
    asr_only_ms = (t1 - t0) * 1000.0
    polish_ms = (t2 - t1) * 1000.0
    asr_plus = (t2 - t0) * 1000.0
    queue_wait_ms = max(0.0, (t0 - enqueued_at) * 1000.0)
    e2e = max(0.0, (t2 - enqueued_at) * 1000.0)
    rtf_asr = (asr_only_ms / 1000.0) / audio_seconds if audio_seconds > 0 else 0.0
    return {
        "asr_only_ms": asr_only_ms,
        "polish_ms": polish_ms,
        "asr_plus_polish_ms": asr_plus,
        "queue_wait_ms": queue_wait_ms,
        "utterance_e2e_ms": e2e,
        "rtf_asr": rtf_asr,
        "audio_seconds": audio_seconds,
    }


def build_engine_for_profile(
    *,
    profile: str,
    gigaam_chunk_s: float,
    force_mock: bool,
) -> Any:
    from jazz_scribe.asr.config import AsrConfig
    from jazz_scribe.asr.factory import build_asr_engine
    from jazz_scribe.asr.mock import MockAsrEngine

    if force_mock:
        return MockAsrEngine()
    cfg = AsrConfig(
        engine="auto",
        profile=profile,
        language="ru",
        gigaam_chunk_s=float(gigaam_chunk_s),
    )
    return build_asr_engine(cfg)


def run_cell_fixture(
    cell: MatrixCell,
    *,
    wav_paths: list[Path],
    run_kind: str,
    field_machine: bool,
    force_mock: bool,
    max_segments: int | None = None,
) -> dict[str, Any]:
    use_mock = bool(force_mock) or run_kind == "ci_mock"
    # Fixture-matrix cells: keep ci_mock; remap unimplemented long_sim/live_* labels.
    cell_kind = "ci_mock" if run_kind == "ci_mock" else effective_fixture_run_kind(run_kind)
    engine = build_engine_for_profile(
        profile=cell.profile,
        gigaam_chunk_s=cell.gigaam_chunk_s,
        force_mock=use_mock,
    )
    asr_only: list[float] = []
    polish: list[float] = []
    plus: list[float] = []
    e2e: list[float] = []
    qwait: list[float] = []
    rtf: list[float] = []
    used_paths: list[str] = []
    for path in wav_paths:
        pcm, rate = load_wav_pcm16(path)
        windows = split_pcm_windows(pcm, rate, cell.window_seconds)
        for i, chunk in enumerate(windows):
            sample = time_segment_on_engine(
                engine=engine,
                polish_enabled=cell.polish,
                pcm=chunk,
                sample_rate=rate,
                seq=i,
            )
            asr_only.append(sample["asr_only_ms"])
            polish.append(sample["polish_ms"])
            plus.append(sample["asr_plus_polish_ms"])
            e2e.append(sample["utterance_e2e_ms"])
            qwait.append(sample["queue_wait_ms"])
            rtf.append(sample["rtf_asr"])
            if max_segments is not None and len(asr_only) >= max_segments:
                break
        used_paths.append(str(path))
        if max_segments is not None and len(asr_only) >= max_segments:
            break

    segs = len(asr_only)
    rtf_pipeline: list[float] = []
    for i in range(segs):
        if rtf[i] > 0 and asr_only[i] > 0:
            audio_s = (asr_only[i] / 1000.0) / rtf[i]
            if audio_s > 0:
                rtf_pipeline.append((plus[i] / 1000.0) / audio_s)
    mirror = {
        "metrics_schema_version": 2,
        "median_rtf": aggregate_rtf(rtf_pipeline),
        "p50_latency_ms": aggregate_ms(plus)["p50"],
        "p95_latency_ms": aggregate_ms(plus)["p95"],
        "max_latency_ms": aggregate_ms(plus)["max"],
    }

    metrics = metric_block(
        asr_only_ms=asr_only,
        polish_ms=polish,
        asr_plus_polish_ms=plus,
        utterance_e2e_ms=e2e,
        queue_wait_ms=qwait,
        rtf_asr=rtf,
        run_meta_mirror=mirror,
    )
    engine_name = getattr(engine, "name", None)
    model = getattr(engine, "model", None)
    return {
        "run_id": cell.run_id,
        "run_kind": cell_kind,
        "profile": cell.profile,
        "polish": cell.polish,
        "window_seconds": cell.window_seconds,
        "gigaam_chunk_s": cell.gigaam_chunk_s,
        "meeting_id": None,
        "segment_count": segs,
        "confidence": confidence_for_segments(segs),
        "metrics": metrics,
        "source_audio": {
            "kind": "fixture_corpus" if not use_mock else "synthetic_or_fixture",
            "id": "meeting_ru+smoke_ru",
            "paths": used_paths[:20],
        },
        "measured": is_field_measured(
            run_kind=cell_kind,
            field_machine=field_machine,
            segment_count=segs,
            force_mock=use_mock,
            engine_name=engine_name if isinstance(engine_name, str) else None,
        ),
        "engine": engine_name,
        "model": model,
    }


def pin_threads_optional(n: int | None) -> None:
    """Optional OMP/affinity pin (off by default — Q5)."""
    if n is None:
        return
    threads = max(1, int(n))
    os.environ["OMP_NUM_THREADS"] = str(threads)
    os.environ["MKL_NUM_THREADS"] = str(threads)
    os.environ["OPENBLAS_NUM_THREADS"] = str(threads)
    os.environ["NUMEXPR_NUM_THREADS"] = str(threads)
    try:
        import torch

        torch.set_num_threads(threads)
    except Exception:  # noqa: BLE001
        pass


def write_report(out_dir: Path, report: dict[str, Any]) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "report.json"
    md_path = out_dir / "report.md"
    json_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    md_path.write_text(render_report_md(report), encoding="utf-8")
    return json_path, md_path
