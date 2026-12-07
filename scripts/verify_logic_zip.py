#!/usr/bin/env python3
"""Проверка logic-zip jazz-scribe (манифест, sha/size, запреты, zip-slip).

Не выполняет код из архива. Exit 0 при успехе.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from build_logic_package import (  # noqa: E402
    LOGIC_HARD_MAX_BYTES,
    MANIFEST_NAME,
    SCHEMA_VERSION,
    is_logic_eligible,
    is_safe_rel_path,
    normalize_version_string,
    validate_manifest_dict,
)
from runtime_fingerprint import (  # noqa: E402
    ALGO_ID,
    normalize_fingerprint_value,
    normalize_rel_path,
)

FORBIDDEN_PREFIXES = (
    "runtime/node/",
    "runtime/browser/",
    "meetings/",
    "logs/",
)


def _norm(name: str) -> str:
    return name.replace("\\", "/")


def _is_forbidden_payload(norm_path: str) -> bool:
    n = normalize_rel_path(norm_path)
    if n == ".env":
        return True
    if n.startswith("models/") and n != "models/manifest.json":
        return True
    for pref in FORBIDDEN_PREFIXES:
        if n.startswith(pref):
            return True
    # runtime/python кроме product overlay
    if n.startswith("runtime/python/"):
        if is_logic_eligible(n):
            return False
        return True
    return False


def verify_logic_zip(
    zip_path: Path,
    *,
    expect_version: str | None = None,
    hard_max: int = LOGIC_HARD_MAX_BYTES,
) -> list[str]:
    errors: list[str] = []
    if not zip_path.is_file():
        return [f"файл не найден: {zip_path}"]

    size = zip_path.stat().st_size
    if size > hard_max:
        errors.append(f"logic-zip size {size} превышает лимит {hard_max}")

    with zipfile.ZipFile(zip_path) as zf:
        names = [_norm(n) for n in zf.namelist()]
        # zip-slip / absolute / ..
        for name in names:
            bare = name.rstrip("/")
            if not bare:
                continue
            if not is_safe_rel_path(bare):
                errors.append(f"небезопасное имя в zip: {name!r}")
                continue
            # Доп. проверка GetFullPath-семантики не нужна: is_safe_rel_path ловит ..

        manifest_names = [n for n in names if normalize_rel_path(n) == MANIFEST_NAME]
        if len(manifest_names) != 1:
            errors.append(f"нужен ровно один {MANIFEST_NAME}, найдено {len(manifest_names)}")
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
        except Exception as exc:  # noqa: BLE001 — собираем в errors
            errors.append(f"runtime_fingerprint: {exc}")

        if doc.get("runtime_fingerprint_algo") not in (None, ALGO_ID):
            # validate_manifest уже ругается; дублируем мягко
            pass

        files = doc.get("files") if isinstance(doc.get("files"), list) else []
        deleted = doc.get("deleted") if isinstance(doc.get("deleted"), list) else []

        # Индекс файловых entry zip (без каталогов и без манифеста)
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
                errors.append(
                    f"лишний файл в zip вне манифеста: {info.filename}"
                )
            if _is_forbidden_payload(key):
                errors.append(f"запрещённый payload в zip: {info.filename}")

        for path in deleted:
            n = normalize_rel_path(str(path))
            if not is_safe_rel_path(str(path)):
                continue  # уже в validate
            if _is_forbidden_payload(n) and n != ".env":
                # удаление .env не должно быть в deleted; запрет runtime — ок как ошибка
                if n.startswith("runtime/node/") or n.startswith("runtime/browser/"):
                    errors.append(f"deleted указывает на forbidden runtime: {path}")

        # schema_version ceiling для будущих установщиков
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
        help="Hard fail size gate (байты)",
    )
    args = p.parse_args(argv)
    errs = verify_logic_zip(
        args.zip_path, expect_version=args.expect_version, hard_max=args.hard_max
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
