"""Static local eval-loop dashboard (#37 / issue #108).

Reads ``evals/history/runs.jsonl`` (+ optional runs enrich, state, reports links),
writes self-contained ``index.html`` + ``summary.md``. Stdlib + existing jazz_scribe only.
"""

from __future__ import annotations

import html
import json
import math
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jazz_scribe.selftest.evals_loop import EvalsState, default_evals_dir, repo_root
from jazz_scribe.selftest.report import scrub_secrets

HISTORY_SCHEMA_VERSION = 2
DEFAULT_LIMIT = 50
MAX_LINE_BYTES = 1_048_576
WER_REGRESS_TOL_DEFAULT = 0.05
RTF_REGRESS_REL_DEFAULT = 0.25
METRIC_QUALITIES = frozenset({"measured", "synthetic", "mixed", "unknown"})

_SAFE_RUN_ID_RE = re.compile(r"^[A-Za-z0-9._\-]+$")


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def resolve_under(base: Path, candidate: Path) -> Path:
    """Resolve ``candidate`` and require it stays under ``base`` (no ``..`` escape)."""
    base_r = base.resolve()
    cand = candidate.expanduser()
    if not cand.is_absolute():
        cand = base_r / cand
    resolved = cand.resolve()
    try:
        resolved.relative_to(base_r)
    except ValueError as exc:
        raise ValueError(f"path escapes allow-root {base_r}: {candidate}") from exc
    return resolved


def safe_rel_link(name: str) -> str | None:
    """Allow ``reports/…`` or ``../reports/<safe-run-id>.md`` only (no schemes / deep ``..``)."""
    s = str(name or "").strip().replace("\\", "/")
    if not s or s.startswith("/") or "://" in s:
        return None
    parts = [p for p in s.split("/") if p != ""]
    if not parts or any(p == "." for p in parts):
        return None
    if parts.count("..") > 1:
        return None
    if parts[0] == "..":
        if len(parts) != 3 or parts[1] != "reports":
            return None
        fname = parts[2]
        if not fname.endswith(".md"):
            return None
        stem = fname[: -len(".md")]
        if not _SAFE_RUN_ID_RE.match(stem):
            return None
        return f"../reports/{stem}.md"
    if ".." in parts:
        return None
    if parts[0] != "reports" or len(parts) != 2:
        return None
    fname = parts[1]
    if not fname.endswith(".md"):
        return None
    stem = fname[: -len(".md")]
    if not _SAFE_RUN_ID_RE.match(stem):
        return None
    return f"reports/{stem}.md"


def report_rel_for_run(run_id: str) -> str | None:
    rid = str(run_id or "")
    if not _SAFE_RUN_ID_RE.match(rid):
        return None
    return f"../reports/{rid}.md"


def mean_wer_from_corpora(corpora: list[dict[str, Any]] | None) -> float | None:
    vals: list[float] = []
    for c in corpora or []:
        if not isinstance(c, dict):
            continue
        w = c.get("wer")
        if w is None:
            continue
        try:
            vals.append(float(w))
        except (TypeError, ValueError):
            continue
    if not vals:
        return None
    return sum(vals) / len(vals)


def mean_rtf_from_values(values: list[float | None]) -> float | None:
    vals = [float(v) for v in values if v is not None and isinstance(v, (int, float))]
    if not vals:
        return None
    return sum(vals) / len(vals)


def metric_quality_for_run(rec: dict[str, Any]) -> str:
    """Honesty: perfect_hyp / smoke → synthetic; missing flag → unknown."""
    existing = rec.get("metric_quality")
    if isinstance(existing, str) and existing in METRIC_QUALITIES:
        return existing
    if "perfect_hyp" not in rec:
        return "unknown"
    if bool(rec.get("perfect_hyp")):
        return "synthetic"
    mode = str(rec.get("mode") or "")
    if mode == "smoke":
        # Smoke without perfect_hyp is still not field ASR quality claim.
        return "synthetic"
    return "measured"


def history_schema_version(rec: dict[str, Any]) -> int:
    raw = rec.get("history_schema_version")
    if raw is None:
        return 1
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 1


def load_history_records_dashboard(
    path: Path,
    *,
    limit: int = DEFAULT_LIMIT,
) -> tuple[list[dict[str, Any]], int]:
    """Load last ``limit`` valid history dicts; return (records, skipped_lines)."""
    if not path.is_file():
        return [], 0
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return [], 0
    skipped = 0
    parsed: list[dict[str, Any]] = []
    for ln in text.splitlines():
        if not ln.strip():
            continue
        if len(ln.encode("utf-8", errors="replace")) > MAX_LINE_BYTES:
            skipped += 1
            continue
        try:
            obj = json.loads(ln)
        except json.JSONDecodeError:
            skipped += 1
            continue
        if not isinstance(obj, dict) or not obj.get("run_id"):
            skipped += 1
            continue
        parsed.append(obj)
    if limit > 0:
        parsed = parsed[-limit:]
    return parsed, skipped


def enrich_mean_rtf_from_runs(
    rec: dict[str, Any],
    *,
    evals_dir: Path,
) -> float | None:
    """Best-effort mean RTF from ``evals/runs/<run_id>/`` if missing on the record."""
    if rec.get("mean_rtf") is not None:
        try:
            return float(rec["mean_rtf"])
        except (TypeError, ValueError):
            pass
    run_id = str(rec.get("run_id") or "")
    if not run_id or ".." in run_id or "/" in run_id or "\\" in run_id:
        return None
    run_root = evals_dir / "runs" / run_id
    if not run_root.is_dir():
        return None
    loop_path = run_root / "evals-loop.json"
    rtfs: list[float] = []
    if loop_path.is_file():
        try:
            data = json.loads(loop_path.read_text(encoding="utf-8", errors="replace"))
        except (OSError, json.JSONDecodeError):
            data = None
        if isinstance(data, dict):
            for c in data.get("corpora") or []:
                if not isinstance(c, dict):
                    continue
                metrics = c.get("metrics") if isinstance(c.get("metrics"), dict) else {}
                rtf = metrics.get("rtf") if metrics else None
                if rtf is None:
                    rtf = c.get("rtf")
                if rtf is None:
                    continue
                try:
                    rtfs.append(float(rtf))
                except (TypeError, ValueError):
                    continue
    if not rtfs:
        for report in run_root.glob("*/selftest-report.json"):
            try:
                data = json.loads(report.read_text(encoding="utf-8", errors="replace"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(data, dict):
                continue
            metrics = data.get("metrics") if isinstance(data.get("metrics"), dict) else {}
            rtf = metrics.get("rtf") if metrics else None
            if rtf is None:
                continue
            try:
                rtfs.append(float(rtf))
            except (TypeError, ValueError):
                continue
    return mean_rtf_from_values(rtfs)


def normalize_run_view(
    rec: dict[str, Any],
    *,
    evals_dir: Path,
    enrich_rtf: bool = True,
) -> dict[str, Any]:
    """Flatten history row into a RunView dict (scrubbed)."""
    corpora = list(rec.get("corpora") or []) if isinstance(rec.get("corpora"), list) else []
    mean_wer = rec.get("mean_wer")
    if mean_wer is None:
        mean_wer = mean_wer_from_corpora(corpora)
    else:
        try:
            mean_wer = float(mean_wer)
        except (TypeError, ValueError):
            mean_wer = mean_wer_from_corpora(corpora)

    mean_rtf = rec.get("mean_rtf")
    if mean_rtf is not None:
        try:
            mean_rtf = float(mean_rtf)
        except (TypeError, ValueError):
            mean_rtf = None
    if mean_rtf is None and enrich_rtf:
        mean_rtf = enrich_mean_rtf_from_runs(rec, evals_dir=evals_dir)

    quality = metric_quality_for_run(rec)
    # Synthetic / smoke must not claim measured RTF as ASR speed.
    display_rtf = mean_rtf
    rtf_label = "measured"
    if quality != "measured":
        rtf_label = "synthetic" if quality == "synthetic" else quality
        # Keep numeric for charts only when measured; else still expose nullable series
        # but UI badges it. Numbers may be ~0 for perfect_hyp — honesty via label.

    golden_fail = False
    for c in corpora:
        if isinstance(c, dict) and c.get("golden") and c.get("pass") is False:
            golden_fail = True
            break

    jev = rec.get("jev")
    jev_view = None
    if isinstance(jev, dict):
        jev_view = {
            "skipped": bool(jev.get("skipped")),
            "pass": jev.get("pass"),
            "model": jev.get("model"),
            "cases": jev.get("cases"),
        }

    view = {
        "run_id": str(rec.get("run_id")),
        "started_at": rec.get("started_at"),
        "ended_at": rec.get("ended_at"),
        "mode": rec.get("mode"),
        "target_tier": rec.get("target_tier"),
        "asr_profile": rec.get("asr_profile"),
        "perfect_hyp": rec.get("perfect_hyp"),
        "pass": rec.get("pass"),
        "live_skipped": rec.get("live_skipped"),
        "app_version": rec.get("app_version"),
        "history_schema_version": history_schema_version(rec),
        "mean_wer": mean_wer,
        "mean_rtf": display_rtf,
        "rtf_quality": rtf_label,
        "metric_quality": quality,
        "golden_fail": golden_fail,
        "jev": jev_view,
        "corpora": corpora,
        "report_rel": None,
    }
    rid = str(rec.get("run_id") or "")
    rel = report_rel_for_run(rid)
    if rel and (evals_dir / "reports" / f"{rid}.md").is_file():
        view["report_rel"] = rel
    return scrub_secrets(view)  # noqa: RET504 — mutate report_rel before scrub


def _corpus_id_set(run: dict[str, Any]) -> frozenset[str] | None:
    """Corpus ids for regression matching; None if corpora data is missing/unusable."""
    raw = run.get("corpora")
    if not isinstance(raw, list) or not raw:
        return None
    ids: list[str] = []
    for item in raw:
        if not isinstance(item, dict):
            return None
        cid = item.get("id")
        if cid is None or cid == "":
            return None
        ids.append(str(cid))
    return frozenset(ids)


def _runs_comparable_for_regression(cand: dict[str, Any], run: dict[str, Any]) -> bool:
    """Same mode/perfect_hyp/quality class, asr_profile, and corpus id set (Refs #236)."""
    if cand.get("mode") != run.get("mode"):
        return False
    if cand.get("perfect_hyp") != run.get("perfect_hyp"):
        return False
    if cand.get("metric_quality") != run.get("metric_quality"):
        # Prefer comparable honesty class when both known.
        if (
            cand.get("metric_quality") in {"measured", "synthetic"}
            and run.get("metric_quality") in {"measured", "synthetic"}
        ):
            return False
    # Missing profile on either side → not comparable (no false WER/RTF).
    if cand.get("asr_profile") is None or run.get("asr_profile") is None:
        return False
    if cand.get("asr_profile") != run.get("asr_profile"):
        return False
    cand_corpora = _corpus_id_set(cand)
    run_corpora = _corpus_id_set(run)
    if cand_corpora is None or run_corpora is None:
        return False
    if cand_corpora != run_corpora:
        return False
    return True


def compute_regressions(
    runs: list[dict[str, Any]],
    *,
    wer_tol: float = WER_REGRESS_TOL_DEFAULT,
    rtf_rel: float = RTF_REGRESS_REL_DEFAULT,
) -> list[dict[str, Any]]:
    """Recompute WER/RTF regressions vs previous comparable run.

    Comparable = same mode, perfect_hyp, metric_quality class, asr_profile,
    and frozenset of corpora[].id. Missing profile/corpora → no match (Refs #236).
    RTF still requires both measured; no env fingerprint in history schema 2.
    """
    out: list[dict[str, Any]] = []
    for i, run in enumerate(runs):
        messages: list[str] = []
        if run.get("golden_fail"):
            messages.append("golden corpus failed")
        prev = None
        for j in range(i - 1, -1, -1):
            cand = runs[j]
            if not _runs_comparable_for_regression(cand, run):
                continue
            prev = cand
            break
        if prev is None:
            if messages:
                out.append({"run_id": run["run_id"], "vs": None, "messages": messages})
            continue
        cur_w = run.get("mean_wer")
        prev_w = prev.get("mean_wer")
        if cur_w is not None and prev_w is not None:
            delta = float(cur_w) - float(prev_w)
            if delta > wer_tol:
                messages.append(
                    f"mean_wer +{delta:.4f} vs previous run {prev.get('run_id')} "
                    f"(tol {wer_tol})"
                )
        if (
            run.get("metric_quality") == "measured"
            and prev.get("metric_quality") == "measured"
            and run.get("mean_rtf") is not None
            and prev.get("mean_rtf") is not None
        ):
            prev_rtf = float(prev["mean_rtf"])
            cur_rtf = float(run["mean_rtf"])
            if prev_rtf > 0 and (cur_rtf - prev_rtf) / prev_rtf > rtf_rel:
                pct = 100.0 * (cur_rtf - prev_rtf) / prev_rtf
                messages.append(
                    f"mean_rtf +{pct:.1f}% vs previous measured run {prev.get('run_id')} "
                    f"(warn >{int(rtf_rel * 100)}%)"
                )
        if messages:
            out.append(
                {
                    "run_id": run["run_id"],
                    "vs": prev.get("run_id"),
                    "messages": messages,
                }
            )
    return out


def build_dashboard_model(
    *,
    evals_dir: Path,
    limit: int = DEFAULT_LIMIT,
    wer_tol: float = WER_REGRESS_TOL_DEFAULT,
    rtf_rel: float = RTF_REGRESS_REL_DEFAULT,
    measured_only: bool = False,
    include_synthetic: bool = True,
    enrich_rtf: bool = True,
) -> dict[str, Any]:
    ed = evals_dir.resolve()
    hist_path = ed / "history" / "runs.jsonl"
    records, skipped = load_history_records_dashboard(hist_path, limit=limit)
    runs = [
        normalize_run_view(r, evals_dir=ed, enrich_rtf=enrich_rtf) for r in records
    ]
    if measured_only or not include_synthetic:
        runs = [r for r in runs if r.get("metric_quality") == "measured"]

    schemas = sorted({int(r.get("history_schema_version") or 1) for r in runs}) or []
    state = EvalsState.load(ed / "state.json")
    state_dict = state.to_dict() if (ed / "state.json").is_file() else None

    series_labels = [r["run_id"] for r in runs]
    series_wer = [r.get("mean_wer") for r in runs]
    series_rtf = [
        r.get("mean_rtf") if r.get("metric_quality") == "measured" else None for r in runs
    ]
    series_tier = [r.get("target_tier") for r in runs]
    series_pass = [bool(r.get("pass")) for r in runs]
    series_quality = [r.get("metric_quality") for r in runs]

    regressions = compute_regressions(runs, wer_tol=wer_tol, rtf_rel=rtf_rel)
    jev_rows = []
    for r in runs:
        j = r.get("jev")
        if j is None:
            continue
        jev_rows.append(
            {
                "run_id": r["run_id"],
                "skipped": j.get("skipped"),
                "pass": j.get("pass"),
                "cases": j.get("cases"),
                "model": j.get("model"),
            }
        )

    syn = sum(1 for r in runs if r.get("metric_quality") == "synthetic")
    meas = sum(1 for r in runs if r.get("metric_quality") == "measured")
    unk = sum(1 for r in runs if r.get("metric_quality") == "unknown")
    honesty: dict[str, Any] = {
        "synthetic_run_count": syn,
        "measured_run_count": meas,
        "unknown_run_count": unk,
    }
    if syn and not meas:
        honesty["warning"] = (
            "Все прогоны в окне — synthetic/perfect_hyp/smoke; "
            "не выдавать WER=0 / RTF за измеренное качество ASR"
        )
    elif unk:
        honesty["warning"] = (
            "Есть legacy-строки без perfect_hyp (metric_quality=unknown)"
        )

    model = {
        "generated_at": _utc_now(),
        "evals_dir": str(ed),
        "history_schema_seen": schemas,
        "state": state_dict,
        "skipped_lines": skipped,
        "runs": runs,
        "series": {
            "labels": series_labels,
            "mean_wer": series_wer,
            "mean_rtf": series_rtf,
            "target_tier": series_tier,
            "pass": series_pass,
            "metric_quality": series_quality,
        },
        "regressions": regressions,
        "jev": jev_rows,
        "honesty": honesty,
        "thresholds": {
            "wer_regress_tol": wer_tol,
            "rtf_regress_rel": rtf_rel,
        },
    }
    return scrub_secrets(model)


def _fmt_num(v: Any, digits: int = 4) -> str:
    if v is None:
        return "—"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    if math.isnan(f) or math.isinf(f):
        return "—"
    return f"{f:.{digits}f}".rstrip("0").rstrip(".")


def render_summary_md(model: dict[str, Any]) -> str:
    honesty = model.get("honesty") or {}
    state = model.get("state")
    lines = [
        "# Eval loop dashboard",
        "",
        f"- Generated: `{model.get('generated_at')}`",
        f"- Evals dir: `{model.get('evals_dir')}`",
        f"- History schemas seen: `{model.get('history_schema_seen')}`",
        f"- Skipped lines: **{model.get('skipped_lines', 0)}**",
        f"- Runs: **{len(model.get('runs') or [])}** "
        f"(measured={honesty.get('measured_run_count')}, "
        f"synthetic={honesty.get('synthetic_run_count')}, "
        f"unknown={honesty.get('unknown_run_count')})",
        "",
    ]
    if honesty.get("warning"):
        lines.extend([f"> **Honesty:** {honesty['warning']}", ""])
    if state:
        lines.extend(
            [
                "## State",
                "",
                f"- target_tier: **{state.get('target_tier')}**",
                f"- streak_pass: {state.get('streak_pass')}/"
                f"{state.get('promote_after_n')}",
                f"- last_run_id: `{state.get('last_run_id')}`",
                f"- asr_profile: `{state.get('asr_profile')}`",
                "",
            ]
        )
    lines.extend(
        [
            "## Runs",
            "",
            "| run_id | mode | quality | tier | pass | mean_wer | mean_rtf | jev | report |",
            "|--------|------|---------|------|------|----------|----------|-----|--------|",
        ]
    )
    for r in model.get("runs") or []:
        jev = r.get("jev")
        if jev is None:
            jev_s = "—"
        elif jev.get("skipped"):
            jev_s = "skip"
        else:
            jev_s = f"pass={jev.get('pass')}"
        report = r.get("report_rel") or ""
        report_cell = f"[md]({report})" if report else "—"
        rtf_cell = _fmt_num(r.get("mean_rtf"), 3)
        if r.get("metric_quality") != "measured" and r.get("mean_rtf") is not None:
            rtf_cell = f"{rtf_cell}*"
        row = (
            "| `{rid}` | `{mode}` | **{q}** | {tier} | {p} | "
            "{wer} | {rtf} | {jev} | {rep} |"
        ).format(
            rid=r.get("run_id"),
            mode=r.get("mode"),
            q=r.get("metric_quality"),
            tier=r.get("target_tier"),
            p=r.get("pass"),
            wer=_fmt_num(r.get("mean_wer")),
            rtf=rtf_cell,
            jev=jev_s,
            rep=report_cell,
        )
        lines.append(row)
    lines.append("")
    lines.append("\\* RTF on synthetic/unknown runs is not a measured ASR speed claim.")
    lines.append("")

    regs = model.get("regressions") or []
    lines.extend(["## Regressions", ""])
    if not regs:
        lines.append("_None in window._")
        lines.append("")
    else:
        for reg in regs:
            lines.append(f"- `{reg.get('run_id')}` vs `{reg.get('vs')}`:")
            for msg in reg.get("messages") or []:
                lines.append(f"  - {msg}")
        lines.append("")

    jev_rows = model.get("jev") or []
    lines.extend(["## Jev", ""])
    if not jev_rows:
        lines.append("_No Jev summaries in window._")
        lines.append("")
    else:
        lines.extend(
            [
                "| run_id | skipped | pass | cases | model |",
                "|--------|---------|------|-------|-------|",
            ]
        )
        for j in jev_rows:
            lines.append(
                f"| `{j.get('run_id')}` | {j.get('skipped')} | {j.get('pass')} | "
                f"{j.get('cases')} | `{j.get('model')}` |"
            )
        lines.append("")

    lines.extend(
        [
            "## Notes",
            "",
            "- HTML twin: [`index.html`](index.html) (self-contained, no CDN).",
            "- WER regression tol vs previous comparable run "
            "(same mode/perfect_hyp/asr_profile/corpora ids): "
            f"`{(model.get('thresholds') or {}).get('wer_regress_tol')}`.",
            "- RTF warn only for **measured** comparable pairs "
            f"(+{_rtf_warn_pct(model)}% rel).",
            "",
        ]
    )
    return "\n".join(lines)


def _rtf_warn_pct(model: dict[str, Any]) -> int:
    raw = (model.get("thresholds") or {}).get("rtf_regress_rel") or 0.25
    return int(float(raw) * 100)


def _json_for_script(data: Any) -> str:
    """Embed JSON in ``<script type=application/json>`` safely."""
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    # Prevent breaking out of the script element / HTML parsers.
    raw = raw.replace("<", "\\u003c").replace(">", "\\u003e")
    raw = raw.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return raw


def render_index_html(model: dict[str, Any]) -> str:
    """Self-contained HTML + inline CSS/JS (no CDN)."""
    data_json = _json_for_script(model)
    # Title uses escaped text only.
    title = html.escape("jazz-scribe eval dashboard")
    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{title}</title>
<style>
:root {{
  --bg: #f6f4ef;
  --ink: #1c1a17;
  --muted: #5c574e;
  --card: #fffdf8;
  --line: #d9d2c4;
  --ok: #1f6b3a;
  --bad: #8b1e1e;
  --syn: #6b5a2a;
  --meas: #1a4f7a;
  --unk: #6a6a6a;
  --bar: #2f6f8f;
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; font-family: "IBM Plex Sans", "Segoe UI", sans-serif;
  background: radial-gradient(1200px 600px at 10% -10%, #e7efe8, transparent),
              linear-gradient(160deg, #f6f4ef, #ebe4d7);
  color: var(--ink); line-height: 1.45;
}}
header {{
  padding: 1.5rem 1.25rem 0.75rem; border-bottom: 1px solid var(--line);
  background: rgba(255,253,248,0.85); backdrop-filter: blur(4px);
}}
header h1 {{ margin: 0 0 0.35rem; font-size: 1.55rem; letter-spacing: -0.02em; }}
header p {{ margin: 0; color: var(--muted); font-size: 0.95rem; }}
main {{ padding: 1rem 1.25rem 2.5rem; max-width: 1100px; margin: 0 auto; }}
.banner {{
  background: #fff3cd; border: 1px solid #e0c56a; color: #5c4a10;
  padding: 0.75rem 1rem; border-radius: 6px; margin: 1rem 0;
}}
.grid {{ display: grid; gap: 1rem; grid-template-columns: 1fr; }}
@media (min-width: 900px) {{ .grid.two {{ grid-template-columns: 1.2fr 0.8fr; }} }}
section {{
  background: var(--card); border: 1px solid var(--line); border-radius: 8px;
  padding: 0.9rem 1rem 1.1rem;
}}
section h2 {{ margin: 0 0 0.6rem; font-size: 1.05rem; }}
table {{ width: 100%; border-collapse: collapse; font-size: 0.88rem; }}
th, td {{ text-align: left; padding: 0.35rem 0.4rem; border-bottom: 1px solid var(--line);
  vertical-align: top; }}
th {{ color: var(--muted); font-weight: 600; }}
.badge {{
  display: inline-block; padding: 0.1rem 0.45rem; border-radius: 4px;
  font-size: 0.75rem; font-weight: 600; letter-spacing: 0.02em;
}}
.badge.synthetic {{ background: #f3e6c0; color: var(--syn); }}
.badge.measured {{ background: #d7e8f5; color: var(--meas); }}
.badge.unknown, .badge.mixed {{ background: #ececec; color: var(--unk); }}
.pass-true {{ color: var(--ok); font-weight: 600; }}
.pass-false {{ color: var(--bad); font-weight: 600; }}
.chart {{ width: 100%; height: 160px; display: block; }}
.meta {{ color: var(--muted); font-size: 0.85rem; }}
.empty {{ color: var(--muted); font-style: italic; }}
code {{ font-family: "IBM Plex Mono", Consolas, monospace; font-size: 0.85em; }}
ul.regs {{ margin: 0.25rem 0 0; padding-left: 1.1rem; }}
</style>
</head>
<body>
<header>
  <h1>Eval loop dashboard</h1>
  <p class="meta" id="hdr-meta">Loading…</p>
</header>
<main>
  <div id="honesty-banner" class="banner" hidden></div>
  <div class="grid two">
    <section>
      <h2>WER (mean)</h2>
      <canvas id="wer-chart" class="chart" width="640" height="160"
        aria-label="WER series"></canvas>
      <p class="meta">Synthetic points are drawn faintly; measured solid. Null = —.</p>
    </section>
    <section>
      <h2>RTF (measured only)</h2>
      <canvas id="rtf-chart" class="chart" width="640" height="160"
        aria-label="RTF series"></canvas>
      <p class="meta">RTF series omits synthetic/smoke — not an ASR speed claim.</p>
    </section>
  </div>
  <section style="margin-top:1rem">
    <h2>Runs</h2>
    <div id="runs-table"></div>
  </section>
  <div class="grid two" style="margin-top:1rem">
    <section>
      <h2>Regressions</h2>
      <div id="regs"></div>
    </section>
    <section>
      <h2>State / Jev</h2>
      <div id="state-jev"></div>
    </section>
  </div>
</main>
<script type="application/json" id="dashboard-data">{data_json}</script>
<script>
(function () {{
  function esc(s) {{
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }}
  function fmt(v, d) {{
    if (v == null || v === "") return "—";
    var n = Number(v);
    if (!isFinite(n)) return "—";
    return n.toFixed(d).replace(/\\.?0+$/, "");
  }}
  var el = document.getElementById("dashboard-data");
  var model = {{}};
  try {{ model = JSON.parse(el.textContent || "{{}}"); }} catch (e) {{ model = {{}}; }}
  var runs = model.runs || [];
  var honesty = model.honesty || {{}};
  var series = model.series || {{}};
  document.getElementById("hdr-meta").textContent =
    "generated " + (model.generated_at || "?") +
    " · runs " + runs.length +
    " · skipped_lines " + (model.skipped_lines || 0) +
    " · schemas " + JSON.stringify(model.history_schema_seen || []);
  if (honesty.warning) {{
    var b = document.getElementById("honesty-banner");
    b.hidden = false;
    b.textContent = honesty.warning;
  }}
  function drawSeries(canvasId, values, qualities, measuredOnly) {{
    var c = document.getElementById(canvasId);
    if (!c) return;
    var ctx = c.getContext("2d");
    var w = c.width, h = c.height;
    ctx.clearRect(0, 0, w, h);
    ctx.strokeStyle = "#d9d2c4";
    ctx.beginPath();
    ctx.moveTo(24, 8); ctx.lineTo(24, h - 20); ctx.lineTo(w - 8, h - 20);
    ctx.stroke();
    var pts = [];
    for (var i = 0; i < values.length; i++) {{
      var q = (qualities && qualities[i]) || "unknown";
      if (measuredOnly && q !== "measured") continue;
      if (values[i] == null || !isFinite(Number(values[i]))) continue;
      pts.push({{ i: i, v: Number(values[i]), q: q }});
    }}
    if (!pts.length) {{
      ctx.fillStyle = "#5c574e";
      ctx.fillText("no points", 40, h / 2);
      return;
    }}
    var vmin = pts[0].v, vmax = pts[0].v;
    for (var k = 0; k < pts.length; k++) {{
      if (pts[k].v < vmin) vmin = pts[k].v;
      if (pts[k].v > vmax) vmax = pts[k].v;
    }}
    if (vmax === vmin) {{ vmax = vmin + 1e-6; }}
    var n = Math.max(values.length - 1, 1);
    function xOf(i) {{ return 24 + (w - 40) * (i / n); }}
    function yOf(v) {{ return (h - 20) - (h - 36) * ((v - vmin) / (vmax - vmin)); }}
    ctx.beginPath();
    for (var j = 0; j < pts.length; j++) {{
      var x = xOf(pts[j].i), y = yOf(pts[j].v);
      if (j === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }}
    ctx.strokeStyle = "#2f6f8f";
    ctx.lineWidth = 2;
    ctx.stroke();
    for (var m = 0; m < pts.length; m++) {{
      var p = pts[m];
      ctx.beginPath();
      ctx.arc(xOf(p.i), yOf(p.v), 3.5, 0, Math.PI * 2);
      ctx.fillStyle = p.q === "measured" ? "#1a4f7a" : (p.q === "synthetic" ? "#c4a35a" : "#888");
      ctx.globalAlpha = p.q === "measured" ? 1 : 0.55;
      ctx.fill();
      ctx.globalAlpha = 1;
    }}
  }}
  drawSeries("wer-chart", series.mean_wer || [], series.metric_quality || [], false);
  drawSeries("rtf-chart", series.mean_rtf || [], series.metric_quality || [], true);

  var tbl = ["<table><thead><tr>",
    "<th>run_id</th><th>mode</th><th>quality</th><th>tier</th><th>pass</th>",
    "<th>WER</th><th>RTF</th><th>jev</th>",
    "</tr></thead><tbody>"];
  if (!runs.length) {{
    tbl.push('<tr><td colspan="8" class="empty">нет прогонов</td></tr>');
  }}
  for (var r = 0; r < runs.length; r++) {{
    var row = runs[r];
    var q = row.metric_quality || "unknown";
    var jev = row.jev;
    var jevS = "—";
    if (jev) jevS = jev.skipped ? "skip" : ("pass=" + String(jev.pass));
    var rtf = fmt(row.mean_rtf, 3);
    if (q !== "measured" && row.mean_rtf != null) rtf += "*";
    tbl.push("<tr>");
    tbl.push("<td><code>" + esc(row.run_id) + "</code></td>");
    tbl.push("<td>" + esc(row.mode) + "</td>");
    tbl.push('<td><span class="badge ' + esc(q) + '">' + esc(q) + "</span></td>");
    tbl.push("<td>" + esc(row.target_tier) + "</td>");
    tbl.push('<td class="pass-' + (row.pass ? "true" : "false") + '">' + esc(row.pass) + "</td>");
    tbl.push("<td>" + esc(fmt(row.mean_wer, 4)) + "</td>");
    tbl.push("<td>" + esc(rtf) + "</td>");
    tbl.push("<td>" + esc(jevS) + "</td>");
    tbl.push("</tr>");
  }}
  tbl.push("</tbody></table>");
  document.getElementById("runs-table").innerHTML = tbl.join("");

  var regs = model.regressions || [];
  var regEl = document.getElementById("regs");
  if (!regs.length) {{
    regEl.innerHTML = '<p class="empty">None in window.</p>';
  }} else {{
    var rh = ["<ul class='regs'>"];
    for (var i = 0; i < regs.length; i++) {{
      var g = regs[i];
      rh.push("<li><code>" + esc(g.run_id) + "</code> vs <code>" + esc(g.vs) + "</code><ul>");
      var msgs = g.messages || [];
      for (var t = 0; t < msgs.length; t++) rh.push("<li>" + esc(msgs[t]) + "</li>");
      rh.push("</ul></li>");
    }}
    rh.push("</ul>");
    regEl.innerHTML = rh.join("");
  }}

  var st = model.state;
  var sj = [];
  if (st) {{
    sj.push("<p><strong>target_tier</strong> " + esc(st.target_tier) +
      " · streak " + esc(st.streak_pass) + "/" + esc(st.promote_after_n) +
      " · last <code>" + esc(st.last_run_id) + "</code></p>");
  }} else {{
    sj.push('<p class="empty">state.json missing</p>');
  }}
  var jevs = model.jev || [];
  if (!jevs.length) {{
    sj.push('<p class="empty">No Jev rows.</p>');
  }} else {{
    sj.push("<table><thead><tr><th>run</th><th>skipped</th><th>pass</th><th>cases</th></tr></thead><tbody>");
    for (var j = 0; j < jevs.length; j++) {{
      var jj = jevs[j];
      sj.push("<tr><td><code>" + esc(jj.run_id) + "</code></td><td>" + esc(jj.skipped) +
        "</td><td>" + esc(jj.pass) + "</td><td>" + esc(jj.cases) + "</td></tr>");
    }}
    sj.push("</tbody></table>");
  }}
  document.getElementById("state-jev").innerHTML = sj.join("");
}})();
</script>
</body>
</html>
"""


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def generate_dashboard(
    *,
    evals_dir: Path | None = None,
    out_dir: Path | None = None,
    limit: int = DEFAULT_LIMIT,
    wer_tol: float = WER_REGRESS_TOL_DEFAULT,
    rtf_rel: float = RTF_REGRESS_REL_DEFAULT,
    measured_only: bool = False,
    include_synthetic: bool = True,
    write_data_json: bool = False,
    allow_root: Path | None = None,
) -> tuple[dict[str, Any], Path, Path]:
    """Build model and write ``index.html`` + ``summary.md``. Returns model, html, md."""
    root = repo_root()
    ed = (evals_dir or default_evals_dir(root)).expanduser()
    if not ed.is_absolute():
        ed = (Path.cwd() / ed).resolve()
    else:
        ed = ed.resolve()
    # Soft allow-root: default repo root; paths may be tmp in tests — only enforce
    # when caller passes allow_root.
    if allow_root is not None:
        ed = resolve_under(allow_root.resolve(), ed)

    od = out_dir
    if od is None:
        od = ed / "dashboard"
    else:
        od = od.expanduser()
        if not od.is_absolute():
            od = (Path.cwd() / od).resolve()
        else:
            od = od.resolve()
    if allow_root is not None:
        od = resolve_under(allow_root.resolve(), od)

    model = build_dashboard_model(
        evals_dir=ed,
        limit=limit,
        wer_tol=wer_tol,
        rtf_rel=rtf_rel,
        measured_only=measured_only,
        include_synthetic=include_synthetic,
    )
    html_path = od / "index.html"
    md_path = od / "summary.md"
    atomic_write_text(html_path, render_index_html(model))
    atomic_write_text(md_path, render_summary_md(model))
    if write_data_json:
        atomic_write_text(
            od / "data.json",
            json.dumps(model, ensure_ascii=False, indent=2) + "\n",
        )
    return model, html_path, md_path
