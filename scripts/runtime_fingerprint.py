#!/usr/bin/env python3
"""runtime_fingerprint path-size-v1 для portable jazz-scribe.

Алгоритм (design docs/design/release-channels-ru.md §4):
  - обход файлов под runtime/python и runtime/node;
  - исключение product overlay jazz_scribe / dist-info / editable;
  - нормализация пути: \\ → /, trim ./, lowercase;
  - пары (path, size), сортировка по path;
  - SHA-256 от UTF-8 конкатенации "{path}\\n{size}\\n".

Симлинки → RuntimeFingerprintError (portable layout обязан быть плоским).
"""

from __future__ import annotations

import argparse
import hashlib
import re
from pathlib import Path, PurePosixPath

ALGO_ID = "path-size-v1"
RUNTIME_ROOTS = ("runtime/python", "runtime/node")

# Исключения product overlay (case-insensitive match нормализованного пути).
_PRODUCT_OVERLAY_RE = re.compile(
    r"^runtime/python/lib/site-packages/"
    r"(?:jazz_scribe(?:/|$)|jazz_scribe-[^/]*\.dist-info(?:/|$)|"
    r"__editable__\.[^/]*jazz_scribe[^/]*(?:/|$))",
    re.IGNORECASE,
)


class RuntimeFingerprintError(ValueError):
    """Ошибка обхода или формата отпечатка."""


def normalize_rel_path(path: str) -> str:
    """Нормализовать относительный путь для fingerprint."""
    p = path.replace("\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    p = PurePosixPath(p).as_posix()
    if p.startswith("/"):
        p = p.lstrip("/")
    # Схлопнуть пустые сегменты уже сделал PurePosixPath; lowercase — канон.
    return p.lower()


def is_product_overlay_path(normalized_path: str) -> bool:
    """True, если путь — код/метаданные пакета jazz_scribe в site-packages."""
    return bool(_PRODUCT_OVERLAY_RE.match(normalized_path))


def is_under_runtime_roots(normalized_path: str) -> bool:
    for root in RUNTIME_ROOTS:
        if normalized_path == root or normalized_path.startswith(root + "/"):
            return True
    return False


def should_include_path(normalized_path: str) -> bool:
    if not is_under_runtime_roots(normalized_path):
        return False
    if is_product_overlay_path(normalized_path):
        return False
    # runtime/browser не входит в отпечаток.
    if normalized_path == "runtime/browser" or normalized_path.startswith(
        "runtime/browser/"
    ):
        return False
    return True


def collect_path_size_pairs(root: Path) -> list[tuple[str, int]]:
    """Собрать отсортированные пары (normalized_path, size) под root."""
    root = root.resolve()
    if not root.is_dir():
        raise RuntimeFingerprintError(f"корень установки не каталог: {root}")

    pairs: list[tuple[str, int]] = []
    for abs_path in root.rglob("*"):
        if not abs_path.is_file() and not abs_path.is_symlink():
            continue
        try:
            rel = abs_path.relative_to(root).as_posix()
        except ValueError as exc:
            raise RuntimeFingerprintError(f"путь вне корня: {abs_path}") from exc
        norm = normalize_rel_path(rel)
        if not should_include_path(norm):
            continue
        if abs_path.is_symlink():
            raise RuntimeFingerprintError(
                f"symlink/reparse не допускается в runtime fingerprint: {norm}"
            )
        size = abs_path.stat().st_size
        pairs.append((norm, int(size)))

    pairs.sort(key=lambda x: x[0])
    return pairs


def serialize_pairs(pairs: list[tuple[str, int]]) -> bytes:
    chunks: list[str] = []
    for path, size in pairs:
        chunks.append(f"{path}\n{size}\n")
    return "".join(chunks).encode("utf-8")


def digest_pairs(pairs: list[tuple[str, int]]) -> str:
    return hashlib.sha256(serialize_pairs(pairs)).hexdigest()


def normalize_fingerprint_value(value: str) -> str:
    """Вернуть канон sha256:<64 hex lowercase>."""
    if value is None:
        raise RuntimeFingerprintError("пустой runtime_fingerprint")
    raw = str(value).strip()
    if not raw:
        raise RuntimeFingerprintError("пустой runtime_fingerprint")
    if raw.lower().startswith("sha256:"):
        hexpart = raw.split(":", 1)[1].strip()
    else:
        hexpart = raw
    hexpart = hexpart.lower()
    if not re.fullmatch(r"[0-9a-f]{64}", hexpart):
        raise RuntimeFingerprintError(f"некорректный fingerprint: {value!r}")
    return f"sha256:{hexpart}"


def fingerprints_equal(left: str, right: str) -> bool:
    return normalize_fingerprint_value(left) == normalize_fingerprint_value(right)


def compute_runtime_fingerprint(root: Path) -> dict[str, object]:
    """Посчитать fingerprint для корня portable-установки / OutDir."""
    pairs = collect_path_size_pairs(root)
    digest = digest_pairs(pairs)
    return {
        "algo": ALGO_ID,
        "runtime_fingerprint": f"sha256:{digest}",
        "runtime_fingerprint_algo": ALGO_ID,
        "file_count": len(pairs),
        "pairs": pairs,
    }


def format_runtime_fingerprint_file(fingerprint: str, *, algo: str = ALGO_ID) -> str:
    """Содержимое файла RUNTIME_FINGERPRINT (ASCII, две строки + перевод строки)."""
    canon = normalize_fingerprint_value(fingerprint)
    return f"{algo}\n{canon}\n"


def parse_runtime_fingerprint_file(text: str) -> tuple[str, str]:
    """Разобрать RUNTIME_FINGERPRINT → (algo, sha256:hex)."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        raise RuntimeFingerprintError("RUNTIME_FINGERPRINT: нужно минимум 2 непустые строки")
    algo = lines[0]
    fp = normalize_fingerprint_value(lines[1])
    return algo, fp


def write_runtime_fingerprint_file(root: Path, *, fingerprint: str | None = None) -> Path:
    """Записать RUNTIME_FINGERPRINT в корень; вернуть путь к файлу."""
    if fingerprint is None:
        info = compute_runtime_fingerprint(root)
        fingerprint = str(info["runtime_fingerprint"])
        algo = str(info["algo"])
    else:
        algo = ALGO_ID
        fingerprint = normalize_fingerprint_value(fingerprint)
    out = root / "RUNTIME_FINGERPRINT"
    out.write_text(format_runtime_fingerprint_file(fingerprint, algo=algo), encoding="ascii")
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path, help="Корень portable layout / установки")
    p.add_argument(
        "--write",
        action="store_true",
        help="Записать файл RUNTIME_FINGERPRINT в корень",
    )
    p.add_argument(
        "--json",
        action="store_true",
        help="Печать JSON с file_count и fingerprint (без полного списка pairs)",
    )
    args = p.parse_args(argv)

    info = compute_runtime_fingerprint(args.root)
    if args.write:
        write_runtime_fingerprint_file(
            args.root, fingerprint=str(info["runtime_fingerprint"])
        )
    if args.json:
        import json

        print(
            json.dumps(
                {
                    "algo": info["algo"],
                    "runtime_fingerprint": info["runtime_fingerprint"],
                    "file_count": info["file_count"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(info["runtime_fingerprint"])
        print(f"algo={info['algo']} files={info['file_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
