"""Shipped docs/runbook must not use relative links to paths outside portable zip.

Refs #239. Portable layout: docs/runbook + HARD gate paths + bridge/config/glossaries/
examples/mock-first-meeting (see packaging/required-portable-paths.toml and
scripts/package-windows.ps1). Repo-only trees stay on GitHub blob/tree URLs.
"""

from __future__ import annotations

import re
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parents[1]
RUNBOOK = ROOT / "docs" / "runbook"
MANIFEST = ROOT / "packaging" / "required-portable-paths.toml"
MD_LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")
VERSION_RE = re.compile(r'^version\s*=\s*"([^"]+)"', re.M)

# Exact files copied into full zip (gate + packaging).
_SHIPPED_EXACT = frozenset(
    {
        "docs/cli-options-ru.md",
        "docs/cli-options-en.md",
        "config/jazz-scribe.toml.example",
        "config/selftest.toml",
        "config/asr_glossary.toml",
        "examples/mock-first-meeting/run.cmd",
        "bridge/README.md",
    }
)

_SHIPPED_PREFIXES = (
    "docs/runbook/",
    "examples/mock-first-meeting/",
    "config/glossaries/",
    "prompts/",
    "packaging/",
    "bridge/",
    "models/",
    "runtime/",
    "scripts/update-jazz-scribe",
    "scripts/runtime_fingerprint",
)


def _package_version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    m = VERSION_RE.search(text)
    assert m, "version missing in pyproject.toml"
    return m.group(1)


def _load_repo_only_prefixes() -> tuple[str, ...]:
    data = tomllib.loads(MANIFEST.read_text(encoding="utf-8"))
    paths = list(data.get("repo_only", {}).get("paths") or [])
    return tuple(paths)


def _is_shipped(repo_rel: str) -> bool:
    path = repo_rel.split("#", 1)[0].replace("\\", "/")
    if path in _SHIPPED_EXACT:
        return True
    if path == "config/evals.toml" or path.startswith("evals/"):
        return False
    if path.startswith("config/"):
        return path in _SHIPPED_EXACT or path.startswith("config/glossaries/")
    for prefix in _SHIPPED_PREFIXES:
        if path == prefix.rstrip("/") or path.startswith(prefix):
            return True
    return False


def _resolve_repo_rel(src: Path, href: str) -> str | None:
    href = href.strip()
    if href.startswith(("http://", "https://", "mailto:", "#")):
        return None
    path_part = href.split("#", 1)[0]
    if not path_part:
        return None
    target = (src.parent / path_part).resolve()
    try:
        return target.relative_to(ROOT).as_posix()
    except ValueError as exc:
        raise AssertionError(
            f"path traversal / outside repo: {src.relative_to(ROOT)} -> {href}"
        ) from exc


def test_runbook_relative_links_stay_inside_portable_layout() -> None:
    bad: list[str] = []
    for md in sorted(RUNBOOK.rglob("*.md")):
        text = md.read_text(encoding="utf-8", errors="replace")
        for match in MD_LINK_RE.finditer(text):
            href = match.group(2).strip()
            resolved = _resolve_repo_rel(md, href)
            if resolved is None:
                continue
            if not _is_shipped(resolved):
                bad.append(
                    f"{md.relative_to(ROOT).as_posix()}: relative {href!r} -> {resolved}"
                )
    assert not bad, (
        "relative runbook links must resolve inside portable zip layout "
        f"(or use GitHub URLs); broken ({len(bad)}):\n" + "\n".join(bad[:20])
    )


def test_repo_only_prefixes_documented_in_manifest() -> None:
    """Ensure design/adr/verification/research stay repo-only (no HARD expansion)."""
    prefixes = _load_repo_only_prefixes()
    required = (
        "docs/design/",
        "docs/adr/",
        "docs/verification/",
        "docs/research/",
        "evals/",
        "config/evals.toml",
    )
    missing = [p for p in required if p not in prefixes]
    assert not missing, f"repo_only missing: {missing}"


def test_hard_gate_unchanged_for_docs_trees() -> None:
    data = tomllib.loads(MANIFEST.read_text(encoding="utf-8"))
    hard = data.get("hard", {}).get("paths") or []
    forbidden_prefixes = (
        "docs/design/",
        "docs/adr/",
        "docs/verification/",
        "docs/research/",
        "docs/architecture/",
        "evals/",
    )
    leaked = [
        p
        for p in hard
        if any(p == fp.rstrip("/") or p.startswith(fp) for fp in forbidden_prefixes)
    ]
    assert not leaked, f"HARD gate must not include repo-only trees: {leaked}"


def test_github_blob_pins_match_package_version() -> None:
    """Pins use current package version so zip honesty matches shipped VERSION."""
    ver = _package_version()
    needle = f"github.com/ca11mebaraka/jazz-scribe/blob/v{ver}/"
    tree_needle = f"github.com/ca11mebaraka/jazz-scribe/tree/v{ver}/"
    other_pins: list[str] = []
    pin_re = re.compile(
        r"https://github\.com/ca11mebaraka/jazz-scribe/(?:blob|tree)/v([^/]+)/"
    )
    for md in RUNBOOK.rglob("*.md"):
        for match in pin_re.finditer(md.read_text(encoding="utf-8", errors="replace")):
            pinned = match.group(1)
            if pinned != ver:
                other_pins.append(f"{md.relative_to(ROOT)}: v{pinned}")
    assert not other_pins, (
        f"runbook GitHub pins must use v{ver} (package version); found: {other_pins[:10]}"
    )
    # Smoke: at least one rewritten link exists after #239 remediation.
    found = False
    for md in RUNBOOK.rglob("*.md"):
        text = md.read_text(encoding="utf-8", errors="replace")
        if needle in text or tree_needle in text:
            found = True
            break
    assert found, "expected at least one GitHub blob/tree link pinned to package version"
