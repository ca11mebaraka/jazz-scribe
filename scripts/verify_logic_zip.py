#!/usr/bin/env python3
"""Проверка logic-zip jazz-scribe (манифест, sha/size, запреты, zip-slip, zip-bomb).

Не выполняет код из архива. Exit 0 при успехе.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from build_logic_package import (  # noqa: E402
    LOGIC_HARD_MAX_BYTES,
    LOGIC_MAX_ZIP_ENTRIES,
    LOGIC_UNCOMPRESSED_MAX_BYTES,
    MANIFEST_NAME,
    SCHEMA_VERSION,
    is_logic_eligible,
    is_protected_install_path,
    is_safe_rel_path,
    normalize_version_string,
    validate_manifest_dict,
)
from runtime_fingerprint import (  # noqa: E402
    ALGO_ID,
    normalize_fingerprint_value,
    normalize_rel_path,
)


def _norm(name: str) -> str:
    return name.replace("\\", "/")


def _is_forbidden_payload(norm_path: str) -> bool:
    """True если path нельзя класть в logic files[] / zip payload (B1)."""
    n = normalize_rel_path(norm_path)
    if is_protected_install_path(n):
        return True
    if not is_logic_eligible(n) and n != MANIFEST_NAME:
        return True
    return False


def verify_logic_zip(
    zip_path: Path,
    *,
    expect_version: str | None = None,
    hard_max: int = LOGIC_HARD_MAX_BYTES,
    uncompressed_max: int = LOGIC_UNCOMPRESSED_MAX_BYTES,
    max_entries: int = LOGIC_MAX_ZIP_ENTRIES,
) -> list[str]:
    errors: list[str] = []
    if not zip_path.is_file():
        return [f"файл не найден: {zip_path}"]

    size = zip_path.stat().st_size
    if size > hard_max:
        errors.append(f"logic-zip size {size} превышает лимит {hard_max}")

    with zipfile.ZipFile(zip_path) as zf:
        names = [_norm(n) for n in zf.namelist()]
        # zip-slip / absolute / .. / ADS / reserved
        for name in names:
            bare = name.rstrip("/")
            if not bare:
                continue
            if not is_safe_rel_path(bare):
                errors.append(f"небезопасное имя в zip: {name!r}")

        # B3: uncompressed budget + entry count (по заявленным ZipInfo.file_size)
        file_infos = [i for i in zf.infolist() if not _norm(i.filename).endswith("/")]
        if len(file_infos) > max_entries:
            errors.append(
                f"слишком много entry в zip: {len(file_infos)} > {max_entries}"
            )
        unc_total = 0
        for info in file_infos:
            unc_total += int(info.file_size)
            if int(info.file_size) < 0:
                errors.append(f"отрицательный file_size: {info.filename}")
        if unc_total > uncompressed_max:
            errors.append(
                f"uncompressed total {unc_total} превышает лимит {uncompressed_max}"
            )

        manifest_names = [n for n in names if normalize_rel_path(n) == MANIFEST_NAME]
        if len(manifest_names) != 1:
            errors.append(
                f"нужен ровно один {MANIFEST_NAME}, найдено {len(manifest_names)}"
            )
            return errors

        try:
            raw = zf.read(manifest_names[0])
            doc = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            errors.append(f"не удалось прочитать {MANIFEST_NAME}: {exc}")
            return errors

        if not isinstance(doc, dict):
            errors.append("logic-manifest.json должен быть объектом")
            return errors

        errors.extend(validate_manifest_dict(doc))

        if expect_version:
            exp = normalize_version_string(expect_version)
            got = normalize_version_string(str(doc.get("version", "")))
            if exp and got and exp != got:
                errors.append(f"version манифеста {got!r} != ожидаемой {exp!r}")

        try:
            normalize_fingerprint_value(str(doc.get("runtime_fingerprint", "")))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"runtime_fingerprint: {exc}")

        files = doc.get("files") if isinstance(doc.get("files"), list) else []
        deleted = doc.get("deleted") if isinstance(doc.get("deleted"), list) else []

        file_entries: dict[str, zipfile.ZipInfo] = {}
        for info in zf.infolist():
            name = _norm(info.filename)
            if name.endswith("/"):
                continue
            if normalize_rel_path(name) == MANIFEST_NAME:
                continue
            key = normalize_rel_path(name)
            if key in file_entries:
                errors.append(f"дубликат entry в zip: {name}")
            file_entries[key] = info

        manifest_keys: set[str] = set()
        for item in files:
            if not isinstance(item, dict):
                continue
            path = str(item.get("path", ""))
            key = normalize_rel_path(path)
            manifest_keys.add(key)
            if _is_forbidden_payload(path):
                errors.append(f"запрещённый path в files[]: {path}")
            info = file_entries.get(key)
            if info is None:
                errors.append(f"в zip нет файла из files[]: {path}")
                continue
            data = zf.read(info)
            actual_size = len(data)
            # B3: сверка заявленного ZipInfo.file_size с фактическими байтами
            if actual_size != int(info.file_size):
                errors.append(
                    f"ZipInfo.file_size mismatch {path}: "
                    f"declared={info.file_size} actual={actual_size}"
                )
            try:
                expected_size = int(item.get("size"))
            except (TypeError, ValueError):
                expected_size = -1
            if actual_size != expected_size:
                errors.append(
                    f"size mismatch {path}: zip={actual_size} manifest={expected_size}"
                )
            actual_sha = hashlib.sha256(data).hexdigest()
            expected_sha = str(item.get("sha256", "")).lower()
            if actual_sha != expected_sha:
                errors.append(f"sha256 mismatch {path}")

        for key, info in file_entries.items():
            if key not in manifest_keys:
                errors.append(f"лишний файл в zip вне манифеста: {info.filename}")
            if _is_forbidden_payload(key):
                errors.append(f"запрещённый payload в zip: {info.filename}")

        # B1: любой deleted с protected / non-eligible
        for path in deleted:
            p = str(path)
            n = normalize_rel_path(p)
            if not is_safe_rel_path(p):
                continue  # уже в validate
            if is_protected_install_path(n) or not is_logic_eligible(n):
                errors.append(f"запрещённый path в deleted[]: {path}")

        try:
            sv = int(doc.get("schema_version", -1))
            if sv > SCHEMA_VERSION:
                errors.append(
                    f"schema_version {sv} новее поддерживаемой {SCHEMA_VERSION}"
                )
        except (TypeError, ValueError):
            errors.append("schema_version не int")

    return errors


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("zip_path", type=Path)
    p.add_argument("--expect-version", default=None)
    p.add_argument(
        "--hard-max",
        type=int,
        default=LOGIC_HARD_MAX_BYTES,
        help="Hard fail compressed size gate (байты)",
    )
    p.add_argument(
        "--uncompressed-max",
        type=int,
        default=LOGIC_UNCOMPRESSED_MAX_BYTES,
        help="Hard fail uncompressed total (байты)",
    )
    p.add_argument(
        "--max-entries",
        type=int,
        default=LOGIC_MAX_ZIP_ENTRIES,
        help="Max file entries in zip",
    )
    args = p.parse_args(argv)
    errs = verify_logic_zip(
        args.zip_path,
        expect_version=args.expect_version,
        hard_max=args.hard_max,
        uncompressed_max=args.uncompressed_max,
        max_entries=args.max_entries,
    )
    warns = [e for e in errs if e.startswith("WARNING")]
    hard = [e for e in errs if not e.startswith("WARNING")]
    for e in errs:
        print(e)
    if hard:
        print(f"FAIL: {len(hard)} error(s)")
        return 1
    print("OK logic-zip")
    if warns:
        print(f"({len(warns)} warning(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
