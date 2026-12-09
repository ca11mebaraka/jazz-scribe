"""Selftest report writers (json + md) without secrets."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


_SECRET_KEYS = {
    "password",
    "token",
    "sdkkey",
    "sdk_key",
    "secret",
    "authorization",
    "api_key",
    "apikey",
    "jazz_sdk_key",
    "typesafe_api_key",
    "room_password",
    "psw",
}


def scrub_secrets(obj: Any) -> Any:
    """Drop secret-like keys; scrub free-text values (psw=, env secrets)."""
    from jazz_scribe.secret_scrub import scrub_text

    if isinstance(obj, list):
        return [scrub_secrets(x) for x in obj]
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            key = str(k).lower().replace("-", "_")
            if any(s in key for s in _SECRET_KEYS):
                out[f"{k}_present"] = bool(v)
                if isinstance(v, str):
                    out[f"{k}_length"] = len(v)
                continue
            out[k] = scrub_secrets(v)
        return out
    if isinstance(obj, str):
        return scrub_text(obj)
    return obj


@dataclass
class SelftestReport:
    schema: int = 1
    started_at: str = ""
    ended_at: str = ""
    mode: str = "offline"
    room_created: bool = False
    participants: list[str] = field(default_factory=list)
    corpus: str = ""
    asr_profile: str = "balanced"
    asr_engine: str = "mock"
    tts_provider: str = "fixture"
    metrics: dict[str, Any] = field(default_factory=dict)
    utterances: list[dict[str, Any]] = field(default_factory=list)
    pass_: bool = False
    failed_checks: list[str] = field(default_factory=list)
    baseline_compare: dict[str, Any] | None = None
    app_version: str = ""
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        raw = asdict(self)
        raw["pass"] = raw.pop("pass_")
        return scrub_secrets(raw)


def write_report_json(report: SelftestReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


def write_report_md(report: SelftestReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    d = report.to_dict()
    m = d.get("metrics") or {}
    lines = [
        f"# Selftest report ({d.get('mode')})",
        "",
        f"- Started: {d.get('started_at')}",
        f"- Ended: {d.get('ended_at')}",
        f"- Corpus: `{d.get('corpus')}`",
        f"- ASR: `{d.get('asr_engine')}` / profile `{d.get('asr_profile')}`",
        f"- TTS: `{d.get('tts_provider')}`",
        f"- Pass: **{d.get('pass')}**",
        "",
        "## Metrics",
        "",
        "| Metric | Value |",
        "|--------|-------|",
        f"| WER | {m.get('wer')} |",
        f"| CER | {m.get('cer')} |",
        f"| attribution_accuracy | {m.get('attribution_accuracy')} |",
        f"| audio_loss_ratio | {m.get('audio_loss_ratio')} |",
        f"| remote_max_rms | {m.get('remote_max_rms')} |",
        f"| latency_to_final_ms p50/p95 | "
        f"{(m.get('latency_to_final_ms') or {}).get('p50')} / "
        f"{(m.get('latency_to_final_ms') or {}).get('p95')} |",
        f"| total_wall_ms | {m.get('total_wall_ms')} |",
        f"| playlist_audio_ms | {m.get('playlist_audio_ms')} |",
        f"| audio_seconds | {m.get('audio_seconds')} |",
        f"| rtf | {m.get('rtf')} |",
        "",
    ]
    stages = m.get("stage_timings_ms") or {}
    if stages:
        lines += [
            "## Stage timings (ms)",
            "",
            "| Stage | ms |",
            "|-------|----|",
        ]
        for key in (
            "chromium_ms",
            "tts_ms",
            "playlist_audio_ms",
            "room_publish_capture_ms",
            "asr_ms",
            "score_ms",
            "total_wall_ms",
        ):
            if key in stages:
                lines.append(f"| {key} | {stages[key]} |")
        lines.append("")

    files = m.get("files") or []
    if files:
        lines += [
            "## Files",
            "",
            "| File | duration_s | has_ref |",
            "|------|------------|---------|",
        ]
        for frow in files:
            lines.append(
                f"| `{frow.get('file')}` | {frow.get('duration_s')} | "
                f"{frow.get('has_ref')} |"
            )
        lines.append("")

    failed = d.get("failed_checks") or []
    if failed:
        lines += ["## Failed checks", ""]
        lines += [f"- {x}" for x in failed]
        lines.append("")
    if d.get("baseline_compare"):
        lines += [
            "## Baseline compare",
            "",
            "```json",
            json.dumps(d["baseline_compare"], ensure_ascii=False, indent=2),
            "```",
            "",
        ]
    lines += [
        "## Utterances",
        "",
    ]
    for u in d.get("utterances") or []:
        if u.get("file") or u.get("hyp_text") is not None or u.get("error"):
            wer_s = u.get("wer")
            cer_s = u.get("cer")
            score = ""
            if wer_s is not None or cer_s is not None:
                score = f" WER={wer_s} CER={cer_s}"
            err = (u.get("error") or u.get("note") or "").replace("\n", " ").strip()
            hyp = (u.get("hyp_text") or "").replace("\n", " ").strip()
            if len(hyp) > 160:
                hyp = hyp[:157] + "…"
            if err and not hyp:
                body = f"ERROR: {err}"
            elif err:
                body = f"{hyp} (note: {err})"
            else:
                body = hyp
            lines.append(
                f"- `{u.get('file') or u.get('ref_id')}` "
                f"duration_s={u.get('duration_s')}{score}: {body}"
            )
        else:
            lines.append(
                f"- `{u.get('ref_id')}` WER={u.get('wer')} CER={u.get('cer')} "
                f"aligned={u.get('aligned')} attr={u.get('attribution_ok')}"
            )
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def new_report(**kwargs: Any) -> SelftestReport:
    started = kwargs.pop("started_at", None) or _utc_now()
    return SelftestReport(started_at=started, **kwargs)
