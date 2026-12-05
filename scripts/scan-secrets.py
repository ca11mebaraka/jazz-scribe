#!/usr/bin/env python3
"""Lightweight secret / credential pattern scan (gitleaks-like, no binary dep).

Scans tracked text files for high-risk patterns. Never prints matched secret
values — only path, line, and rule id. Exit 1 when --fail and findings exist.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SKIP_DIR_PARTS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "dist",
    ".cache",
    "meetings",
    "models",
    "logs",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    "uploads",
}

SKIP_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".wav",
    ".mp3",
    ".ogg",
    ".flac",
    ".bin",
    ".onnx",
    ".gguf",
    ".zip",
    ".exe",
    ".dll",
    ".pyd",
    ".so",
    ".whl",
    ".pdf",
}

# Paths that intentionally contain fake credentials for unit tests.
ALLOWLIST_PREFIXES = (
    "tests/",
    "bridge/test/",
    "testdata/",
)

# (rule_id, compiled pattern). Patterns must not be so broad they match docs.
RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "private-key-block",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    ),
    (
        "aws-access-key",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    ),
    (
        "github-pat",
        re.compile(r"\bghp_[A-Za-z0-9]{36,}\b"),
    ),
    (
        "github-fine-grained",
        re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    ),
    (
        "slack-token",
        re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    ),
    (
        "generic-api-assignment",
        re.compile(
            r"(?i)\b(api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token)"
            r"\s*=\s*['\"][^'\"]{12,}['\"]"
        ),
    ),
    (
        "jazz-sdk-key-assignment",
        re.compile(
            r"(?i)\bJAZZ_SDK_KEY\s*=\s*['\"]?[A-Za-z0-9_\-]{16,}"
        ),
    ),
    (
        "typesafe-key-assignment",
        re.compile(
            r"(?i)\bTYPESAFE_API_KEY\s*=\s*['\"]?[A-Za-z0-9_\-]{16,}"
        ),
    ),
    (
        "room-password-assignment",
        re.compile(
            r"(?i)\bJAZZ_ROOM_PASSWORD\s*=\s*['\"]?\S{4,}"
        ),
    ),
]


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    rule: str


def _tracked_files() -> list[Path]:
    try:
        out = subprocess.check_output(
            ["git", "ls-files", "-z"],
            cwd=ROOT,
            stderr=subprocess.DEVNULL,
        )
        rels = [p for p in out.decode("utf-8", errors="replace").split("\0") if p]
        return [ROOT / rel for rel in rels]
    except (subprocess.CalledProcessError, FileNotFoundError):
        return [p for p in ROOT.rglob("*") if p.is_file()]


def _should_skip(path: Path) -> bool:
    try:
        rel = path.relative_to(ROOT)
    except ValueError:
        return True
    rel_s = str(rel).replace("\\", "/")
    if any(rel_s.startswith(p) for p in ALLOWLIST_PREFIXES):
        return True
    if any(part in SKIP_DIR_PARTS for part in rel.parts):
        return True
    if path.suffix.lower() in SKIP_SUFFIXES:
        return True
    # Allow .env.example (placeholders only); real .env is gitignored.
    name = path.name.lower()
    if name in {".env", "credentials.json"}:
        return False  # still scan if somehow tracked
    return False


def scan_files(paths: list[Path]) -> list[Finding]:
    findings: list[Finding] = []
    for path in paths:
        if _should_skip(path):
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if b"\0" in raw[:8192]:
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                text = raw.decode("cp1251")
            except UnicodeDecodeError:
                continue
        rel = str(path.relative_to(ROOT)).replace("\\", "/")
        # Allow documented examples that assign empty / placeholder values.
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if "CHANGEME" in line or "your-" in line.lower() or "xxx" in line.lower():
                continue
            if re.search(r"(?i)=\s*['\"]?(true|false|null|none|example|placeholder)", line):
                continue
            for rule_id, pat in RULES:
                if pat.search(line):
                    # .env.example uses empty assignments — skip empty-ish.
                    if "example" in rel.lower() and ("=" in line) and (
                        line.rstrip().endswith("=") or "replace" in line.lower()
                    ):
                        continue
                    findings.append(Finding(path=rel, line=i, rule=rule_id))
                    break
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fail",
        action="store_true",
        help="Exit 1 when findings are present",
    )
    parser.add_argument(
        "--history",
        action="store_true",
        help="Also scan recent git history blobs (slower; best-effort)",
    )
    args = parser.parse_args(argv)

    findings = scan_files(_tracked_files())

    if args.history:
        try:
            log = subprocess.check_output(
                ["git", "log", "-n", "50", "--all", "--pretty=format:%H"],
                cwd=ROOT,
                text=True,
            )
            for commit in [c for c in log.splitlines() if c.strip()]:
                try:
                    names = subprocess.check_output(
                        ["git", "diff-tree", "--no-commit-id", "--name-only", "-r", commit],
                        cwd=ROOT,
                        text=True,
                        stderr=subprocess.DEVNULL,
                    )
                except subprocess.CalledProcessError:
                    continue
                for name in names.splitlines():
                    rel = name.replace("\\", "/")
                    if not name or Path(name).suffix.lower() in SKIP_SUFFIXES:
                        continue
                    if any(rel.startswith(p) for p in ALLOWLIST_PREFIXES):
                        continue
                    try:
                        blob = subprocess.check_output(
                            ["git", "show", f"{commit}:{name}"],
                            cwd=ROOT,
                            stderr=subprocess.DEVNULL,
                        )
                    except subprocess.CalledProcessError:
                        continue
                    if b"\0" in blob[:8192]:
                        continue
                    try:
                        text = blob.decode("utf-8")
                    except UnicodeDecodeError:
                        continue
                    for i, line in enumerate(text.splitlines(), start=1):
                        for rule_id, pat in RULES:
                            if pat.search(line):
                                findings.append(
                                    Finding(
                                        path=f"{commit[:10]}:{name}",
                                        line=i,
                                        rule=f"history:{rule_id}",
                                    )
                                )
                                break
        except (subprocess.CalledProcessError, FileNotFoundError):
            print("history scan skipped (git unavailable)", file=sys.stderr)

    # Deduplicate
    uniq = sorted({(f.path, f.line, f.rule) for f in findings})
    if not uniq:
        print("scan-secrets: clean (no findings)")
        return 0

    print(f"scan-secrets: {len(uniq)} finding(s) (values not shown)")
    for path, line, rule in uniq:
        print(f"  {path}:{line}  [{rule}]")
    return 1 if args.fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
