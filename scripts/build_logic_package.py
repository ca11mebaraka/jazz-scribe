#!/usr/bin/env python3
"""Сборка jazz-scribe-*-win-x64-logic.zip + logic-manifest.json из full OutDir.

Не пересобирает runtime. Diff относительно base layout (каталог или zip),
либо полный logic tree, если база не задана.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from runtime_fingerprint import (  # noqa: E402
    ALGO_ID,
    RuntimeFingerprintError,
    compute_runtime_fingerprint,
    compute_runtime_fingerprint_from_zip,
    normalize_fingerprint_value,
    normalize_rel_path,
    write_runtime_fingerprint_file,
)

SCHEMA_VERSION = 1
MANIFEST_NAME = "logic-manifest.json"
LOGIC_HARD_MAX_BYTES = 32 * 1024 * 1024  # Q7: сжатый zip ≤ 32 MiB
LOGIC_UNCOMPRESSED_MAX_BYTES = 128 * 1024 * 1024  # B3: сумма ZipInfo.file_size
LOGIC_MAX_ZIP_ENTRIES = 5000  # B3: число файловых entry (без каталогов)

_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")

# Windows reserved device names (N2).
_WIN_RESERVED = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        "com1",
        "com2",
        "com3",
        "com4",
        "com5",
        "com6",
        "com7",
        "com8",
        "com9",
        "lpt1",
        "lpt2",
        "lpt3",
        "lpt4",
        "lpt5",
        "lpt6",
        "lpt7",
        "lpt8",
        "lpt9",
    }
)

# Корни / маски logic-eligible (design §6.2).
_ROOT_FILES = {
    "jazz-scribe.cmd",
    "jazz-scribe.ps1",
    "version",  # сравниваем lowercase
    "license",
    "readme.txt",
    ".env.example",
}

_ALLOWED_PREFIXES = (
    "scripts/",
    "docs/runbook/",
    "docs/cli-options-ru.md",
    "docs/cli-options-en.md",
    "prompts/",
    "config/",
    "examples/",
    "bridge/",
    "models/manifest.json",
    "packaging/ollama.manifest.json",
    "packaging/required-portable-paths.toml",
    "runtime/python/lib/site-packages/jazz_scribe/",
)


def normalize_version_string(value: str | None) -> str | None:
    if value is None or not str(value).strip():
        return None
    v = str(value).strip()
    if v.lower().startswith("v") and len(v) > 1 and v[1].isdigit():
        v = v[1:]
    if _VERSION_RE.fullmatch(v):
        return v
    return None


def compare_semver(left: str, right: str) -> int:
    a = normalize_version_string(left)
    b = normalize_version_string(right)
    if a is None and b is None:
        return 0
    if a is None:
        return -1
    if b is None:
        return 1
    ap = a.split("-", 1)
    bp = b.split("-", 1)
    an = [int(x) for x in ap[0].split(".")]
    bn = [int(x) for x in bp[0].split(".")]
    while len(an) < 3:
        an.append(0)
    while len(bn) < 3:
        bn.append(0)
    for i in range(3):
        if an[i] < bn[i]:
            return -1
        if an[i] > bn[i]:
            return 1
    apre = ap[1] if len(ap) > 1 else ""
    bpre = bp[1] if len(bp) > 1 else ""
    if apre == "" and bpre == "":
        return 0
    if apre == "":
        return 1
    if bpre == "":
        return -1
    if apre < bpre:
        return -1
    if apre > bpre:
        return 1
    return 0


def is_safe_rel_path(path: str) -> bool:
    """Отвергнуть absolute / .. / пустые / NUL / ADS / reserved / trailing .|space (design §7, N2)."""
    if path is None:
        return False
    raw = str(path)
    if "\x00" in raw:
        return False
    # Не trim() целиком до проверки хвоста: «foo » и «foo.» должны отсекаться.
    p = raw.replace("\\", "/")
    if not p or p in (".", "/"):
        return False
    if p.startswith("/") or p.startswith("//"):
        return False
    if re.match(r"^[A-Za-z]:", p):
        return False
    # UNC / mixed
    if p.startswith("//") or p.startswith("\\\\"):
        return False
    parts_raw = p.split("/")
    parts = [x for x in parts_raw if x not in ("", ".")]
    if not parts:
        return False
    for part in parts:
        if part == "..":
            return False
        # NTFS ADS: "file:stream" (исключая drive "C:" уже выше на всём пути)
        if ":" in part:
            return False
        if part.endswith(" ") or part.endswith("."):
            return False
        # reserved: CON, NUL, COM1.txt → stem before first dot
        stem = part.split(".", 1)[0].lower()
        if stem in _WIN_RESERVED:
            return False
    return True


def is_protected_install_path(normalized_path: str) -> bool:
    """Пути, которые logic не имеет права писать/удалять (B1): user data + runtime вне overlay."""
    n = normalize_rel_path(normalized_path)
    if not n:
        return True
    if n == ".env" or n.startswith(".env/"):
        return True
    if n == "meetings" or n.startswith("meetings/"):
        return True
    if n == "logs" or n.startswith("logs/"):
        return True
    if n == "models" or (n.startswith("models/") and n != "models/manifest.json"):
        return True
    if n == "runtime" or n.startswith("runtime/"):
        # product overlay — не protected (логика пакета)
        if is_logic_eligible(n):
            return False
        return True
    return False


def is_logic_eligible(normalized_path: str) -> bool:
    """normalized_path уже lowercase POSIX."""
    if not is_safe_rel_path(normalized_path):
        return False
    # Запреты
    if normalized_path in ("logic-manifest.json", "runtime_fingerprint"):
        return False
    if normalized_path.startswith("runtime/node/"):
        return False
    if normalized_path.startswith("runtime/browser/"):
        return False
    if normalized_path.startswith("meetings/") or normalized_path.startswith("logs/"):
        return False
    if normalized_path == ".env":
        return False
    if normalized_path.startswith("models/") and normalized_path != "models/manifest.json":
        return False
    # runtime/python: только product overlay
    if normalized_path.startswith("runtime/python/"):
        if normalized_path.startswith("runtime/python/lib/site-packages/jazz_scribe/"):
            return True
        if re.match(
            r"^runtime/python/lib/site-packages/jazz_scribe-[^/]*\.dist-info(?:/|$)",
            normalized_path,
        ):
            return True
        if re.match(
            r"^runtime/python/lib/site-packages/__editable__\.[^/]*jazz_scribe",
            normalized_path,
        ):
            return True
        return False

    leaf = PurePosixPath(normalized_path).name
    if "/" not in normalized_path:
        return leaf in _ROOT_FILES or normalized_path in _ROOT_FILES

    if normalized_path == "models/manifest.json":
        return True
    for prefix in _ALLOWED_PREFIXES:
        # Trailing "/" → directory prefix; otherwise exact file path.
        if prefix.endswith("/"):
            if normalized_path.startswith(prefix):
                return True
        elif normalized_path == prefix:
            return True
    # dist-info может быть с разным регистром имени — уже lowercase
    if re.match(
        r"^runtime/python/lib/site-packages/jazz_scribe-[^/]*\.dist-info/",
        normalized_path,
    ):
        return True
    return False


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _iter_files(root: Path) -> list[Path]:
    root = root.resolve()
    out: list[Path] = []
    for p in root.rglob("*"):
        if p.is_symlink():
            raise RuntimeFingerprintError(f"symlink в layout запрещён: {p}")
        if p.is_file():
            out.append(p)
    return out


def collect_logic_file_map(root: Path) -> dict[str, dict[str, object]]:
    """path (canonical POSIX as stored, lowercase for key) → {path, sha256, size, abs}."""
    root = root.resolve()
    result: dict[str, dict[str, object]] = {}
    for abs_path in _iter_files(root):
        rel = abs_path.relative_to(root).as_posix()
        norm = normalize_rel_path(rel)
        if not is_logic_eligible(norm):
            continue
        # Канон записи в манифест — lowercase POSIX (как fingerprint).
        digest = sha256_file(abs_path)
        size = abs_path.stat().st_size
        result[norm] = {
            "path": norm,
            "sha256": digest,
            "size": size,
            "abs": abs_path,
        }
    return result


def load_logic_map_from_zip(zip_path: Path) -> dict[str, dict[str, object]]:
    result: dict[str, dict[str, object]] = {}
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            name = info.filename.replace("\\", "/")
            if name.endswith("/"):
                continue
            norm = normalize_rel_path(name)
            if not is_logic_eligible(norm):
                continue
            data = zf.read(info)
            result[norm] = {
                "path": norm,
                "sha256": hashlib.sha256(data).hexdigest(),
                "size": len(data),
                "bytes": data,
            }
    return result


def build_delta(
    current: dict[str, dict[str, object]],
    base: dict[str, dict[str, object]] | None,
) -> tuple[list[dict[str, object]], list[str]]:
    """Вернуть (files[], deleted[])."""
    files: list[dict[str, object]] = []
    deleted: list[str] = []
    if base is None:
        for key in sorted(current.keys()):
            entry = current[key]
            files.append(
                {
                    "path": entry["path"],
                    "sha256": entry["sha256"],
                    "size": entry["size"],
                }
            )
        return files, deleted

    for key in sorted(current.keys()):
        cur = current[key]
        prev = base.get(key)
        if (
            prev is None
            or prev["sha256"] != cur["sha256"]
            or int(prev["size"]) != int(cur["size"])
        ):
            files.append(
                {
                    "path": cur["path"],
                    "sha256": cur["sha256"],
                    "size": cur["size"],
                }
            )
    for key in sorted(base.keys()):
        if key not in current:
            deleted.append(key)
    return files, deleted


def validate_manifest_dict(doc: dict) -> list[str]:
    errors: list[str] = []
    if int(doc.get("schema_version", -1)) != SCHEMA_VERSION:
        errors.append(f"schema_version ожидается {SCHEMA_VERSION}")
    ver = normalize_version_string(str(doc.get("version", "")))
    base = normalize_version_string(str(doc.get("base_version", "")))
    if not ver:
        errors.append("version некорректна")
    if not base:
        errors.append("base_version некорректна")
    if ver and base and compare_semver(base, ver) >= 0:
        errors.append("base_version должна быть строго старше version")
    try:
        normalize_fingerprint_value(str(doc.get("runtime_fingerprint", "")))
    except RuntimeFingerprintError as exc:
        errors.append(str(exc))
    if doc.get("runtime_fingerprint_algo") != ALGO_ID:
        errors.append(f"runtime_fingerprint_algo должен быть {ALGO_ID}")
    files = doc.get("files")
    deleted = doc.get("deleted")
    if not isinstance(files, list):
        errors.append("files должен быть массивом")
        files = []
    if not isinstance(deleted, list):
        errors.append("deleted должен быть массивом")
        deleted = []
    if len(files) == 0 and len(deleted) == 0:
        errors.append("пустой logic-пакет (files и deleted пусты)")
    file_paths: set[str] = set()
    for item in files:
        if not isinstance(item, dict):
            errors.append("элемент files не объект")
            continue
        path = str(item.get("path", ""))
        if not is_safe_rel_path(path):
            errors.append(f"небезопасный path в files: {path!r}")
        else:
            n = normalize_rel_path(path)
            if n in file_paths:
                errors.append(f"дубликат path в files: {n}")
            file_paths.add(n)
            if is_protected_install_path(n) or (
                not is_logic_eligible(n) and n != MANIFEST_NAME
            ):
                errors.append(f"path не logic-eligible / защищён: {n}")
        sha = str(item.get("sha256", ""))
        if not re.fullmatch(r"[0-9a-f]{64}", sha.lower()):
            errors.append(f"плохой sha256 для {path}")
        try:
            size = int(item.get("size"))
            if size < 0:
                errors.append(f"отрицательный size для {path}")
        except (TypeError, ValueError):
            errors.append(f"size не int для {path}")
    del_paths: set[str] = set()
    for path in deleted:
        p = str(path)
        if not is_safe_rel_path(p):
            errors.append(f"небезопасный path в deleted: {p!r}")
            continue
        n = normalize_rel_path(p)
        if n in del_paths:
            errors.append(f"дубликат в deleted: {n}")
        del_paths.add(n)
        # B1: deleted только logic-eligible; user data / runtime вне overlay — hard fail.
        if is_protected_install_path(n) or not is_logic_eligible(n):
            errors.append(f"запрещённый path в deleted[]: {p}")
    overlap = file_paths & del_paths
    if overlap:
        errors.append(f"files и deleted пересекаются: {sorted(overlap)[:5]}")
    post = doc.get("post_install")
    if post is None:
        pass
    elif not isinstance(post, list):
        errors.append("post_install должен быть массивом")
    elif any(True for _ in post):
        errors.append("schema 1: post_install должен быть пустым")
    return errors


def build_logic_package(
    layout_dir: Path,
    *,
    version: str,
    base_version: str,
    out_zip: Path,
    base_dir: Path | None = None,
    base_zip: Path | None = None,
    write_fingerprint_file: bool = True,
    created_utc: str | None = None,
    runtime_fingerprint: str | None = None,
    fingerprint_from_zip: Path | None = None,
) -> dict:
    """Собрать logic-zip; вернуть манифест (dict).

    runtime_fingerprint / fingerprint_from_zip: канон для манифеста —
    отпечаток full-zip той же сборки (не обход OutDir, где могут быть
    файлы, не попавшие в Compress-Archive).
    """
    ver = normalize_version_string(version)
    base_ver = normalize_version_string(base_version)
    if not ver:
        raise ValueError(f"некорректная version: {version!r}")
    if not base_ver:
        raise ValueError(f"некорректная base_version: {base_version!r}")
    if compare_semver(base_ver, ver) >= 0:
        raise ValueError("base_version должна быть строго старше version")

    if fingerprint_from_zip is not None:
        fp_info = compute_runtime_fingerprint_from_zip(fingerprint_from_zip)
    elif runtime_fingerprint is not None:
        canon = normalize_fingerprint_value(runtime_fingerprint)
        fp_info = {
            "algo": ALGO_ID,
            "runtime_fingerprint": canon,
            "runtime_fingerprint_algo": ALGO_ID,
            "file_count": None,
            "pairs": [],
        }
    else:
        fp_info = compute_runtime_fingerprint(layout_dir)
    if write_fingerprint_file:
        write_runtime_fingerprint_file(
            layout_dir, fingerprint=str(fp_info["runtime_fingerprint"])
        )

    current = collect_logic_file_map(layout_dir)
    # VERSION обязан быть в files при любом logic-релизе.
    if "version" not in current:
        raise ValueError("в OutDir нет VERSION (обязателен для logic-пакета)")

    base_map: dict[str, dict[str, object]] | None = None
    if base_dir is not None:
        base_map = collect_logic_file_map(base_dir)
    elif base_zip is not None:
        base_map = load_logic_map_from_zip(base_zip)

    files, deleted = build_delta(current, base_map)

    # Q6 / security follow-up: идентичное дерево (нет изменений в logic-eligible) → LOGIC_EMPTY.
    # VERSION попадает в files[] только если реально изменился (не форсируем VERSION-only).
    files_out: list[dict[str, object]] = []
    seen: set[str] = set()
    for item in files:
        key = str(item["path"])
        src = current[key]
        abs_p = Path(src["abs"])  # type: ignore[arg-type]
        rel = abs_p.relative_to(layout_dir.resolve()).as_posix().replace("\\", "/")
        n = normalize_rel_path(rel)
        if n in seen:
            continue
        seen.add(n)
        if is_protected_install_path(n):
            raise ValueError(f"logic delta содержит защищённый path: {rel}")
        files_out.append({"path": rel, "sha256": src["sha256"], "size": src["size"]})
    files_out.sort(key=lambda x: normalize_rel_path(str(x["path"])))

    deleted_out: list[str] = []
    for d in deleted:
        n = normalize_rel_path(d)
        if is_protected_install_path(n) or not is_logic_eligible(n):
            raise ValueError(f"logic deleted содержит защищённый path: {d}")
        deleted_out.append(n)
    deleted_out = sorted(deleted_out)

    if created_utc is None:
        created_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "version": ver,
        "base_version": base_ver,
        "runtime_fingerprint": fp_info["runtime_fingerprint"],
        "runtime_fingerprint_algo": ALGO_ID,
        "created_utc": created_utc,
        "files": files_out,
        "deleted": deleted_out,
        "post_install": [],
    }
    errs = validate_manifest_dict(manifest)
    if errs:
        # Q6: пустой delta — не публикуем (отдельный сигнал).
        if any("пустой logic-пакет" in e for e in errs):
            raise ValueError("LOGIC_EMPTY:" + "; ".join(errs))
        raise ValueError("манифест невалиден: " + "; ".join(errs))

    out_zip = out_zip.resolve()
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    if out_zip.exists():
        out_zip.unlink()

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            MANIFEST_NAME,
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        )
        for item in files_out:
            rel = str(item["path"])
            key = normalize_rel_path(rel)
            abs_p = Path(current[key]["abs"])  # type: ignore[arg-type]
            # Zip entry с forward slashes.
            zf.write(abs_p, arcname=rel.replace("\\", "/"))

    size = out_zip.stat().st_size
    if size > LOGIC_HARD_MAX_BYTES:
        out_zip.unlink(missing_ok=True)
        raise ValueError(
            f"logic-zip {size} байт превышает лимит {LOGIC_HARD_MAX_BYTES} (вероятно попал runtime)"
        )

    return manifest


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-dir", type=Path, required=True, help="Full portable OutDir")
    p.add_argument("--version", required=True)
    p.add_argument("--base-version", required=True)
    p.add_argument("--out-zip", type=Path, required=True)
    p.add_argument("--base-dir", type=Path, default=None)
    p.add_argument("--base-zip", type=Path, default=None)
    p.add_argument("--skip-fingerprint-file", action="store_true")
    p.add_argument(
        "--runtime-fingerprint",
        default=None,
        help="Канонический fingerprint (sha256:…) для logic-manifest; обычно из full-zip",
    )
    p.add_argument(
        "--fingerprint-from-zip",
        type=Path,
        default=None,
        help="Взять runtime_fingerprint из записей full-zip (предпочтительно)",
    )
    args = p.parse_args(argv)

    try:
        manifest = build_logic_package(
            args.out_dir,
            version=args.version,
            base_version=args.base_version,
            out_zip=args.out_zip,
            base_dir=args.base_dir,
            base_zip=args.base_zip,
            write_fingerprint_file=not args.skip_fingerprint_file,
            runtime_fingerprint=args.runtime_fingerprint,
            fingerprint_from_zip=args.fingerprint_from_zip,
        )
    except ValueError as exc:
        msg = str(exc)
        if msg.startswith("LOGIC_EMPTY:"):
            print(msg)
            # Не оставляем прежний logic-zip: иначе CI/повторный прогон
            # мог бы опубликовать устаревший ассет как «пустой delta».
            if args.out_zip.is_file():
                args.out_zip.unlink()
            return 2
        print(f"ОШИБКА: {msg}")
        return 1
    print(
        f"logic-zip OK: {args.out_zip} "
        f"files={len(manifest['files'])} deleted={len(manifest['deleted'])} "
        f"fp={manifest['runtime_fingerprint'][:19]}…"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
