#!/usr/bin/env python3
"""Pre-release checklist for jazz-scribe (candidate rehearsal without bumping tags).

Checks:
  - pyproject version vs CHANGELOG / VERSION markers
  - docs mention current version (or Unreleased for next)
  - no TODO/FIXME in public docs/
  - local markdown links resolve
  - optional: GitHub nightly workflow recent success
  - Jev acceptance gate green on release PR head (network; soft if no runs yet)
  - optional: portable zip structural verify

Exit 0 when all hard checks pass. Use --json for machine output.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

TODO_RE = re.compile(r"\b(TODO|FIXME|XXX)\b")
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
HTTP_LINK_RE = re.compile(r"^https?://", re.I)
VERSION_RE = re.compile(r'^version\s*=\s*"([^"]+)"', re.M)
CHANGELOG_VER_RE = re.compile(r"^## \[([0-9]+\.[0-9]+\.[0-9]+[^\]]*)\]", re.M)


@dataclass
class CheckResult:
    id: str
    ok: bool
    detail: str
    soft: bool = False


@dataclass
class ChecklistReport:
    ok: bool
    package_version: str
    candidate: str | None = None
    checks: list[CheckResult] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "package_version": self.package_version,
            "candidate": self.candidate,
            "checks": [asdict(c) for c in self.checks],
        }


def package_version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    m = VERSION_RE.search(text)
    if not m:
        raise RuntimeError("version not found in pyproject.toml")
    return m.group(1)


def check_changelog(ver: str) -> CheckResult:
    path = ROOT / "CHANGELOG.md"
    text = path.read_text(encoding="utf-8")
    if "## [Unreleased]" not in text:
        return CheckResult("changelog-unreleased", False, "missing ## [Unreleased] section")
    versions = CHANGELOG_VER_RE.findall(text)
    if ver not in versions:
        return CheckResult(
            "changelog-version",
            False,
            f"package {ver} not listed as ## [{ver}] (found {versions[:5]})",
        )
    return CheckResult("changelog-version", True, f"CHANGELOG has [{ver}] + Unreleased")


# Пользовательские / индексные доки: должны упоминать текущую версию пакета.
# Исторические CHANGELOG / release-notes / ADR / verification сюда НЕ входят —
# там намеренно остаются старые номера.
DOCS_VERSION_REF_PATHS: tuple[str, ...] = (
    "README.md",
    "packaging/README.txt",
    "docs/README.md",
    "docs/cli-reference-ru.md",
    "docs/runbook/portable-windows.md",
    "docs/runbook/user-guide-ru.md",
)

def check_docs_version_refs(ver: str) -> CheckResult:
    """User-facing docs must mention the current shipped package version."""
    hits: list[str] = []
    missing: list[str] = []
    for rel in DOCS_VERSION_REF_PATHS:
        path = ROOT / rel
        if not path.is_file():
            missing.append(f"{rel} (missing file)")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if ver in text or f"v{ver}" in text:
            hits.append(rel)
        else:
            missing.append(rel)
    if missing:
        return CheckResult(
            "docs-version-refs",
            False,
            f"package {ver} not mentioned in: {', '.join(missing)}"
            + (f" (ok: {', '.join(hits)})" if hits else ""),
        )
    return CheckResult("docs-version-refs", True, f"version mentioned in: {', '.join(hits)}")


def check_todo_in_docs() -> CheckResult:
    bad: list[str] = []
    docs = ROOT / "docs"
    for path in docs.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() not in {".md", ".txt", ".rst"}:
            continue
        # verification notes may track TODOs; skip verification/ and research spikes
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith("docs/verification/") or rel.startswith("docs/research/"):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith("<!--"):
                continue
            if TODO_RE.search(line):
                bad.append(f"{rel}:{i}")
                if len(bad) >= 20:
                    break
        if len(bad) >= 20:
            break
    if bad:
        return CheckResult(
            "docs-todo-fixme",
            False,
            f"TODO/FIXME in public docs: {', '.join(bad[:10])}",
        )
    return CheckResult("docs-todo-fixme", True, "no TODO/FIXME in public docs/")


def check_local_doc_links() -> CheckResult:
    broken: list[str] = []
    docs = ROOT / "docs"
    roots = [docs, ROOT / "README.md", ROOT / "packaging" / "README.txt"]
    files: list[Path] = []
    for root in roots:
        if root.is_file():
            files.append(root)
        elif root.is_dir():
            files.extend(p for p in root.rglob("*.md") if p.is_file())
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for match in MD_LINK_RE.finditer(text):
            target = match.group(2).strip()
            if not target or target.startswith("#") or target.startswith("mailto:"):
                continue
            if HTTP_LINK_RE.match(target):
                continue
            # strip anchor
            file_part = target.split("#", 1)[0]
            if not file_part:
                continue
            resolved = (path.parent / file_part).resolve()
            try:
                resolved.relative_to(ROOT.resolve())
            except ValueError:
                broken.append(f"{path.relative_to(ROOT)} -> {target} (escapes repo)")
                continue
            if not resolved.exists():
                broken.append(f"{path.relative_to(ROOT)} -> {target}")
            if len(broken) >= 25:
                break
        if len(broken) >= 25:
            break
    if broken:
        return CheckResult(
            "docs-local-links",
            False,
            f"broken local links ({len(broken)}): " + "; ".join(broken[:8]),
        )
    return CheckResult("docs-local-links", True, "local markdown links resolve")


def check_nightly_green(*, token: str | None = None) -> CheckResult:
    """Best-effort: latest Evals nightly conclusion on main."""
    url = (
        "https://api.github.com/repos/ca11mebaraka/jazz-scribe/actions/workflows/"
        "evals-nightly.yml/runs?branch=main&per_page=5"
    )
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "jazz-scribe-release-checklist",
    }
    tok = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return CheckResult(
            "nightly-green",
            True,
            f"skipped (API unavailable: {exc})",
            soft=True,
        )
    runs = data.get("workflow_runs") or []
    if not runs:
        return CheckResult(
            "nightly-green",
            True,
            "no nightly runs yet (schedule pending) — soft OK",
            soft=True,
        )
    latest = runs[0]
    conclusion = latest.get("conclusion")
    status = latest.get("status")
    run_id = latest.get("id")
    if status != "completed":
        return CheckResult(
            "nightly-green",
            True,
            f"latest nightly still {status} (run {run_id}) — soft OK",
            soft=True,
        )
    if conclusion == "success":
        return CheckResult("nightly-green", True, f"latest nightly success (run {run_id})")
    # Nightly may be flaky (Jev/secrets); soft-fail with detail.
    return CheckResult(
        "nightly-green",
        True,
        f"latest nightly conclusion={conclusion} (run {run_id}) — review manually",
        soft=True,
    )


def check_requirements_pins() -> CheckResult:
    ci = ROOT / "requirements" / "ci.txt"
    portable = ROOT / "requirements" / "portable-asr.txt"
    missing = [str(p.relative_to(ROOT)) for p in (ci, portable) if not p.is_file()]
    if missing:
        return CheckResult("requirements-pins", False, f"missing pin files: {missing}")
    ci_txt = ci.read_text(encoding="utf-8")
    port_txt = portable.read_text(encoding="utf-8")
    if "pytest==" not in ci_txt or "ruff==" not in ci_txt:
        return CheckResult("requirements-pins", False, "ci.txt missing pytest== / ruff== pins")
    if "torch==" not in port_txt or "torchaudio==" not in port_txt:
        return CheckResult(
            "requirements-pins", False, "portable-asr.txt missing torch/torchaudio pins"
        )
    return CheckResult(
        "requirements-pins",
        True,
        "ci.txt + portable-asr.txt present with pins",
    )


def check_jev_acceptance_gate(
    *,
    token: str | None = None,
    head_sha: str | None = None,
) -> CheckResult:
    """Require green Jev acceptance workflow on release PR head when runs exist.

    Soft-OK when the workflow has never run yet (first land) or API is unreachable.
    Hard-fail when the latest completed run for the head SHA (or latest overall)
    concluded with failure/cancelled. Owner decision 2026-12-10: release acceptance
    without a green Jev gate is incomplete.
    """
    sha = (head_sha or os.environ.get("JEV_ACCEPTANCE_HEAD_SHA") or "").strip() or None
    url = (
        "https://api.github.com/repos/ca11mebaraka/jazz-scribe/actions/workflows/"
        "jev-acceptance.yml/runs?per_page=20"
    )
    if sha:
        url += f"&head_sha={sha}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "jazz-scribe-release-checklist",
    }
    tok = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError) as exc:
        return CheckResult(
            "jev-acceptance-gate",
            True,
            f"skipped (API unavailable: {exc}); required green on release PR head",
            soft=True,
        )
    runs = data.get("workflow_runs") or []
    if not runs:
        detail = "no jev-acceptance runs yet"
        if sha:
            detail += f" for head {sha[:12]}"
        detail += " — required green on release PR head (soft until first run)"
        return CheckResult("jev-acceptance-gate", True, detail, soft=True)

    # Prefer latest completed run.
    completed = [r for r in runs if r.get("status") == "completed"]
    latest = completed[0] if completed else runs[0]
    conclusion = latest.get("conclusion")
    status = latest.get("status")
    run_id = latest.get("id")
    head = (latest.get("head_sha") or "")[:12]
    if status != "completed":
        return CheckResult(
            "jev-acceptance-gate",
            True,
            f"latest jev-acceptance still {status} (run {run_id}, head {head}) — wait",
            soft=True,
        )
    if conclusion == "success":
        return CheckResult(
            "jev-acceptance-gate",
            True,
            f"jev-acceptance success (run {run_id}, head {head})",
        )
    return CheckResult(
        "jev-acceptance-gate",
        False,
        f"jev-acceptance conclusion={conclusion} (run {run_id}, head {head}) — "
        "release acceptance blocked until green",
    )


def check_jev_acceptance_gate_offline() -> CheckResult:
    """Placeholder listed under --skip-network so the checklist item is visible."""
    return CheckResult(
        "jev-acceptance-gate",
        True,
        "skipped (--skip-network); Jev acceptance gate must be green on release PR head",
        soft=True,
    )


def check_glossary_packaged() -> CheckResult:
    """Release gate: portable zip must ship config/glossaries (verify markers + package copy)."""
    pkg = (ROOT / "scripts" / "package-windows.ps1").read_text(encoding="utf-8")
    ver = (ROOT / "scripts" / "verify_release_zip.py").read_text(encoding="utf-8")
    logic = (ROOT / "scripts" / "build_logic_package.py").read_text(encoding="utf-8")
    missing: list[str] = []
    if "asr_glossary.toml" not in pkg or "glossaries" not in pkg:
        missing.append("package-windows.ps1 must Copy-Item config glossaries + asr_glossary.toml")
    if '"config/asr_glossary.toml"' not in ver or '"config/glossaries/manifest.toml"' not in ver:
        missing.append("verify_release_zip REQUIRED_SUFFIXES must include config glossary paths")
    if "config/glossaries/builtin" not in ver:
        missing.append("verify_release_zip REQUIRED_MARKERS must include config/glossaries/builtin/")
    if '"config/"' not in logic and "'config/'" not in logic:
        missing.append("build_logic_package _ALLOWED_PREFIXES must include config/")
    if not (ROOT / "config" / "asr_glossary.toml").is_file():
        missing.append("repo missing config/asr_glossary.toml")
    if not (ROOT / "config" / "glossaries" / "manifest.toml").is_file():
        missing.append("repo missing config/glossaries/manifest.toml")
    if missing:
        return CheckResult("glossary-in-zip", False, "; ".join(missing))
    return CheckResult(
        "glossary-in-zip",
        True,
        "package/verify/logic include config/glossaries + asr_glossary.toml (opt-in packs)",
    )


def check_portable_docs_paths_gate() -> CheckResult:
    """P0/P1 docs paths: manifest + package-windows copy + verify loader."""
    manifest = ROOT / "packaging" / "required-portable-paths.toml"
    pkg = (ROOT / "scripts" / "package-windows.ps1").read_text(encoding="utf-8")
    ver = (ROOT / "scripts" / "verify_release_zip.py").read_text(encoding="utf-8")
    missing: list[str] = []
    if not manifest.is_file():
        missing.append("missing packaging/required-portable-paths.toml")
    else:
        text = manifest.read_text(encoding="utf-8")
        for needle in (
            "docs/cli-options-ru.md",
            "docs/cli-options-en.md",
            "examples/mock-first-meeting/run.cmd",
            "config/jazz-scribe.toml.example",
            "config/selftest.toml",
        ):
            if needle not in text:
                missing.append(f"manifest hard missing {needle}")
        if "evals/" in text.split("[hard]", 1)[-1].split("[", 1)[0]:
            missing.append("evals must not be in [hard]")
    for needle in (
        "cli-options-ru.md",
        "mock-first-meeting",
        "jazz-scribe.toml.example",
        "selftest.toml",
        "required-portable-paths.toml",
    ):
        if needle not in pkg:
            missing.append(f"package-windows.ps1 missing {needle}")
    if "load_required_portable_paths" not in ver:
        missing.append("verify_release_zip must load required-portable-paths.toml")
    if not (ROOT / "examples" / "mock-first-meeting" / "run.cmd").is_file():
        missing.append("repo missing examples/mock-first-meeting/run.cmd")
    if missing:
        return CheckResult("portable-docs-paths", False, "; ".join(missing))
    return CheckResult(
        "portable-docs-paths",
        True,
        "required-portable-paths.toml + package copy + verify loader OK",
    )


def check_candidate_notes(ver: str, candidate: str | None) -> CheckResult:
    if not candidate:
        return CheckResult(
            "candidate-label",
            True,
            "no candidate label (shipped version check only)",
        )
    # Candidate rehearsal: package still at ver, CHANGELOG Unreleased holds next notes.
    if candidate.startswith(ver):
        return CheckResult(
            "candidate-label",
            False,
            f"candidate {candidate} should be next version (package still {ver})",
            soft=True,
        )
    unreleased = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    # Ensure Unreleased section is non-empty-ish
    m = re.search(r"## \[Unreleased\](.*?)(\n## \[|\Z)", unreleased, re.S)
    body = (m.group(1) if m else "").strip()
    if len(body) < 40:
        return CheckResult(
            "candidate-unreleased",
            False,
            "CHANGELOG [Unreleased] looks empty for candidate notes",
        )
    return CheckResult(
        "candidate-unreleased",
        True,
        f"candidate {candidate}: package stays {ver}; Unreleased notes present",
    )


def run_checklist(
    *,
    candidate: str | None = None,
    zip_path: Path | None = None,
    skip_network: bool = False,
    only: str | None = None,
) -> ChecklistReport:
    ver = package_version()
    checks: list[CheckResult] = [
        check_changelog(ver),
        check_docs_version_refs(ver),
        check_todo_in_docs(),
        check_local_doc_links(),
        check_requirements_pins(),
        check_glossary_packaged(),
        check_portable_docs_paths_gate(),
        check_candidate_notes(ver, candidate),
    ]
    if skip_network:
        checks.append(check_jev_acceptance_gate_offline())
    else:
        checks.append(check_nightly_green())
        checks.append(check_jev_acceptance_gate())
    if zip_path is not None:
        from verify_release_zip import verify  # type: ignore

        errs = verify(zip_path, expect_version=ver)
        hard = [e for e in errs if not e.startswith("WARNING")]
        checks.append(
            CheckResult(
                "portable-zip",
                not hard,
                "OK" if not hard else "; ".join(hard[:5]),
            )
        )
    if only:
        checks = [c for c in checks if c.id == only]
        if not checks:
            checks = [
                CheckResult(
                    only,
                    False,
                    f"unknown check id {only!r}; known: "
                    + ", ".join(
                        sorted(
                            {
                                c.id
                                for c in [
                                    check_changelog(ver),
                                    check_docs_version_refs(ver),
                                    check_todo_in_docs(),
                                    check_local_doc_links(),
                                    check_requirements_pins(),
                                    check_glossary_packaged(),
                                    check_portable_docs_paths_gate(),
                                    check_candidate_notes(ver, candidate),
                                    check_jev_acceptance_gate_offline(),
                                ]
                            }
                        )
                    ),
                )
            ]
    # Hard rule: any non-soft ok=False fails.
    ok = all(c.ok for c in checks if not c.soft)
    return ChecklistReport(ok=ok, package_version=ver, candidate=candidate, checks=checks)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "check",
        nargs="?",
        default=None,
        help="Optional single check id (e.g. docs-version-refs)",
    )
    p.add_argument(
        "--candidate",
        default=None,
        help="Next version label under rehearsal (e.g. 0.1.22); does not bump package",
    )
    p.add_argument("--zip", type=Path, default=None, help="Optional portable zip to verify")
    p.add_argument("--skip-network", action="store_true")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)

    # Allow importing sibling scripts when run as file.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    report = run_checklist(
        candidate=args.candidate,
        zip_path=args.zip,
        skip_network=args.skip_network,
        only=args.check,
    )
    if args.json:
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(f"package_version={report.package_version} candidate={report.candidate}")
        for c in report.checks:
            flag = "OK" if c.ok else "FAIL"
            soft = " (soft)" if c.soft else ""
            print(f"  [{flag}]{soft} {c.id}: {c.detail}")
        print("PASS" if report.ok else "FAIL")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
