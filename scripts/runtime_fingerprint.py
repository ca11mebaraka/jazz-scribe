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
import zipfile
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


def collect_path_size_pairs_from_zip(zip_path: Path) -> list[tuple[str, int]]:
    """Собрать path-size пары из записей zip (без распаковки).

    Источник истины для установленного full-zip: central directory
    (имя + uncompressed size), фильтр should_include_path.
    """
    zip_path = Path(zip_path)
    if not zip_path.is_file():
        raise RuntimeFingerprintError(f"zip не найден: {zip_path}")

    pairs: list[tuple[str, int]] = []
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/")
            if name.endswith("/"):
                continue
            norm = normalize_rel_path(name)
            if not should_include_path(norm):
                continue
            pairs.append((norm, int(info.file_size)))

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


def compute_runtime_fingerprint_from_zip(zip_path: Path) -> dict[str, object]:
    """Посчитать fingerprint по записям full-zip (тот же path-size-v1)."""
    pairs = collect_path_size_pairs_from_zip(zip_path)
    digest = digest_pairs(pairs)
    return {
        "algo": ALGO_ID,
        "runtime_fingerprint": f"sha256:{digest}",
        "runtime_fingerprint_algo": ALGO_ID,
        "file_count": len(pairs),
        "pairs": pairs,
    }


def diff_path_size_pairs(
    base_pairs: list[tuple[str, int]],
    current_pairs: list[tuple[str, int]],
) -> dict[str, object]:
    """Сравнить два набора (path, size): only_in_base / only_in_current / size_changed."""
    base_map = {path: size for path, size in base_pairs}
    current_map = {path: size for path, size in current_pairs}
    only_in_base = sorted(set(base_map) - set(current_map))
    only_in_current = sorted(set(current_map) - set(base_map))
    size_changed = sorted(
        (path, base_map[path], current_map[path])
        for path in set(base_map) & set(current_map)
        if base_map[path] != current_map[path]
    )
    return {
        "only_in_base": only_in_base,
        "only_in_current": only_in_current,
        "size_changed": size_changed,
    }


def format_pair_diff_lines(
    diff: dict[str, object],
    *,
    limit: int = 20,
) -> list[str]:
    """ASCII-строки диагностики дрейфа (до limit штук)."""
    lines: list[str] = []
    for path in diff.get("only_in_base") or []:
        if len(lines) >= limit:
            break
        lines.append(f"only_in_base: {path}")
    for path in diff.get("only_in_current") or []:
        if len(lines) >= limit:
            break
        lines.append(f"only_in_current: {path}")
    for item in diff.get("size_changed") or []:
        if len(lines) >= limit:
            break
        path, old, new = item  # type: ignore[misc]
        lines.append(f"size_changed: {path} {old} -> {new}")
    return lines


def replace_zip_text_member(zip_path: Path, member_name: str, text: str) -> None:
    """Заменить/добавить текстовую запись в zip через временный архив."""
    zip_path = Path(zip_path)
    member_norm = member_name.replace("\\", "/")
    tmp_path = zip_path.with_suffix(zip_path.suffix + ".tmp")
    if tmp_path.exists():
        tmp_path.unlink()
    with zipfile.ZipFile(zip_path, "r") as zin, zipfile.ZipFile(
        tmp_path, "w", compression=zipfile.ZIP_DEFLATED
    ) as zout:
        replaced = False
        for info in zin.infolist():
            name = info.filename.replace("\\", "/")
            if name.endswith("/"):
                zout.writestr(info, b"")
                continue
            if normalize_rel_path(name) == normalize_rel_path(member_norm):
                # Preserve original arcname spelling when replacing.
                data = text.encode("ascii")
                zout.writestr(info.filename, data)
                replaced = True
                continue
            zout.writestr(info, zin.read(info.filename))
        if not replaced:
            zout.writestr(member_norm, text.encode("ascii"))
    tmp_path.replace(zip_path)


def sync_runtime_fingerprint_from_zip(
    zip_path: Path,
    layout_dir: Path | None = None,
    *,
    update_zip: bool = True,
) -> dict[str, object]:
    """Вычислить fingerprint из full-zip; опционально записать в layout и в zip."""
    info = compute_runtime_fingerprint_from_zip(zip_path)
    fp = str(info["runtime_fingerprint"])
    body = format_runtime_fingerprint_file(fp)
    if layout_dir is not None:
        write_runtime_fingerprint_file(layout_dir, fingerprint=fp)
    if update_zip:
        replace_zip_text_member(zip_path, "RUNTIME_FINGERPRINT", body)
    return info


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
    p.add_argument(
        "root",
        type=Path,
        nargs="?",
        default=None,
        help="Корень portable layout / установки (если не --zip / --sync-from-zip)",
    )
    p.add_argument(
        "--zip",
        type=Path,
        default=None,
        help="Считать fingerprint по записям full-zip (path-size-v1)",
    )
    p.add_argument(
        "--sync-from-zip",
        type=Path,
        default=None,
        help="Синхронизировать RUNTIME_FINGERPRINT layout/zip с отпечатком full-zip",
    )
    p.add_argument(
        "--layout",
        type=Path,
        default=None,
        help="OutDir для --sync-from-zip (запись RUNTIME_FINGERPRINT)",
    )
    p.add_argument(
        "--no-update-zip",
        action="store_true",
        help="С --sync-from-zip: не переписывать RUNTIME_FINGERPRINT внутри zip",
    )
    p.add_argument(
        "--write",
        action="store_true",
        help="Записать файл RUNTIME_FINGERPRINT в корень (только для root)",
    )
    p.add_argument(
        "--json",
        action="store_true",
        help="Печать JSON с file_count и fingerprint (без полного списка pairs)",
    )
    args = p.parse_args(argv)

    if args.sync_from_zip is not None:
        info = sync_runtime_fingerprint_from_zip(
            args.sync_from_zip,
            layout_dir=args.layout,
            update_zip=not args.no_update_zip,
        )
    elif args.zip is not None:
        info = compute_runtime_fingerprint_from_zip(args.zip)
    else:
        if args.root is None:
            p.error("нужен root или --zip / --sync-from-zip")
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
                ensure_ascii=True,
                indent=2,
            )
        )
    else:
        print(info["runtime_fingerprint"])
        print(f"algo={info['algo']} files={info['file_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
