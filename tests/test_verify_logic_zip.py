"""Тесты verify_logic_zip + build_logic_package (без Windows runtime)."""

from __future__ import annotations

import importlib.util
import json
import sys
import zipfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _ROOT / "scripts"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_fp = _load("runtime_fingerprint", _SCRIPTS / "runtime_fingerprint.py")
_build = _load("build_logic_package", _SCRIPTS / "build_logic_package.py")
_verify = _load("verify_logic_zip", _SCRIPTS / "verify_logic_zip.py")

build_logic_package = _build.build_logic_package
is_logic_eligible = _build.is_logic_eligible
is_safe_rel_path = _build.is_safe_rel_path
verify_logic_zip = _verify.verify_logic_zip
LOGIC_HARD_MAX_BYTES = _build.LOGIC_HARD_MAX_BYTES


def _make_full_layout(root: Path, *, version: str = "0.1.27") -> None:
    (root / "runtime" / "python" / "Lib" / "site-packages" / "torch").mkdir(parents=True)
    (root / "runtime" / "python" / "Lib" / "site-packages" / "jazz_scribe").mkdir(
        parents=True
    )
    (root / "runtime" / "node").mkdir(parents=True)
    (root / "bridge" / "browser").mkdir(parents=True)
    (root / "scripts").mkdir(parents=True)
    (root / "models").mkdir(parents=True)
    (root / "runtime" / "python" / "python.exe").write_bytes(b"PY")
    (root / "runtime" / "node" / "node.exe").write_bytes(b"NODE")
    (root / "runtime" / "python" / "Lib" / "site-packages" / "torch" / "x.py").write_text(
        "t\n", encoding="utf-8"
    )
    (
        root / "runtime" / "python" / "Lib" / "site-packages" / "jazz_scribe" / "__init__.py"
    ).write_text("__version__='x'\n", encoding="utf-8")
    (root / "bridge" / "browser" / "join_host.bundle.js").write_text(
        "bundle-v1\n", encoding="utf-8"
    )
    (root / "jazz-scribe.cmd").write_text("@echo off\n", encoding="utf-8")
    (root / "VERSION").write_text(version, encoding="ascii")
    (root / "scripts" / "update-jazz-scribe.ps1").write_text("# updater\n", encoding="utf-8")
    (root / "models" / "manifest.json").write_text("{}\n", encoding="utf-8")
    (root / "models" / "weights.bin").write_bytes(b"WEIGHTS")  # not logic-eligible


def test_is_safe_rel_path_rejects_traversal() -> None:
    assert is_safe_rel_path("bridge/x.js")
    assert not is_safe_rel_path("../evil")
    assert not is_safe_rel_path("/abs")
    assert not is_safe_rel_path(r"C:\Windows")
    assert not is_safe_rel_path("a/../../b")


def test_is_logic_eligible_roots() -> None:
    assert is_logic_eligible("bridge/browser/join_host.bundle.js")
    assert is_logic_eligible("version")
    assert is_logic_eligible("models/manifest.json")
    assert is_logic_eligible(
        "runtime/python/lib/site-packages/jazz_scribe/__init__.py"
    )
    assert not is_logic_eligible("runtime/python/python.exe")
    assert not is_logic_eligible("runtime/node/node.exe")
    assert not is_logic_eligible("models/weights.bin")
    assert not is_logic_eligible(".env")


def test_build_and_verify_logic_zip_ok(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    _make_full_layout(out_dir, version="0.1.27")
    base = tmp_path / "base"
    _make_full_layout(base, version="0.1.26")
    (base / "bridge" / "browser" / "join_host.bundle.js").write_text(
        "bundle-old\n", encoding="utf-8"
    )

    zpath = tmp_path / "jazz-scribe-0.1.27-win-x64-logic.zip"
    manifest = build_logic_package(
        out_dir,
        version="0.1.27",
        base_version="0.1.26",
        out_zip=zpath,
        base_dir=base,
    )
    assert manifest["version"] == "0.1.27"
    assert any("join_host.bundle.js" in str(f["path"]) for f in manifest["files"])
    errs = verify_logic_zip(zpath, expect_version="0.1.27")
    assert errs == [], errs


def test_verify_rejects_runtime_inside_logic_zip(tmp_path: Path) -> None:
    zpath = tmp_path / "bad-logic.zip"
    manifest = {
        "schema_version": 1,
        "version": "0.1.27",
        "base_version": "0.1.26",
        "runtime_fingerprint": "sha256:" + ("ab" * 32),
        "runtime_fingerprint_algo": "path-size-v1",
        "files": [
            {
                "path": "runtime/python/python.exe",
                "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                "size": 0,
            }
        ],
        "deleted": [],
        "post_install": [],
    }
    # empty file sha256 of b""
    empty_sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    manifest["files"][0]["sha256"] = empty_sha
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("logic-manifest.json", json.dumps(manifest))
        zf.writestr("runtime/python/python.exe", b"")
    errs = verify_logic_zip(zpath)
    assert any("запрещён" in e or "logic-eligible" in e for e in errs), errs


def test_verify_rejects_zip_slip_name(tmp_path: Path) -> None:
    zpath = tmp_path / "slip.zip"
    manifest = {
        "schema_version": 1,
        "version": "0.1.27",
        "base_version": "0.1.26",
        "runtime_fingerprint": "sha256:" + ("cd" * 32),
        "runtime_fingerprint_algo": "path-size-v1",
        "files": [
            {
                "path": "bridge/ok.js",
                "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                "size": 0,
            }
        ],
        "deleted": [],
        "post_install": [],
    }
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("logic-manifest.json", json.dumps(manifest))
        zf.writestr("bridge/ok.js", b"")
        zf.writestr("../evil.txt", b"x")
    errs = verify_logic_zip(zpath)
    assert any("небезопас" in e for e in errs), errs


def test_verify_size_gate(tmp_path: Path) -> None:
    zpath = tmp_path / "huge.zip"
    # минимальный валидный zip, но hard_max=10
    manifest = {
        "schema_version": 1,
        "version": "0.1.27",
        "base_version": "0.1.26",
        "runtime_fingerprint": "sha256:" + ("ef" * 32),
        "runtime_fingerprint_algo": "path-size-v1",
        "files": [
            {
                "path": "VERSION",
                "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                "size": 0,
            }
        ],
        "deleted": [],
        "post_install": [],
    }
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("logic-manifest.json", json.dumps(manifest))
        zf.writestr("VERSION", b"")
    errs = verify_logic_zip(zpath, hard_max=10)
    assert any("превышает лимит" in e for e in errs), errs
    assert LOGIC_HARD_MAX_BYTES == 32 * 1024 * 1024


def test_b1_verify_rejects_protected_deleted(tmp_path: Path) -> None:
    empty_sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    deleted_paths = (
        ".env",
        "meetings/x.md",
        "logs/a.log",
        "models/w.bin",
        "runtime/python/python.exe",
    )
    for deleted in deleted_paths:
        zpath = tmp_path / f"del-{deleted.replace('/', '_')}.zip"
        manifest = {
            "schema_version": 1,
            "version": "0.1.27",
            "base_version": "0.1.26",
            "runtime_fingerprint": "sha256:" + ("ab" * 32),
            "runtime_fingerprint_algo": "path-size-v1",
            "files": [{"path": "VERSION", "sha256": empty_sha, "size": 0}],
            "deleted": [deleted],
            "post_install": [],
        }
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("logic-manifest.json", json.dumps(manifest))
            zf.writestr("VERSION", b"")
        errs = verify_logic_zip(zpath)
        assert any("deleted" in e for e in errs), (deleted, errs)


def test_b3_verify_rejects_uncompressed_bomb(tmp_path: Path) -> None:
    """Сжатый zip маленький, uncompressed >> лимит."""
    zpath = tmp_path / "bomb.zip"
    # 1 MiB zeros compresses tiny; claim via ZipInfo is automatic from writestr
    blob = b"\x00" * (1024 * 1024)
    digest = __import__("hashlib").sha256(blob).hexdigest()
    manifest = {
        "schema_version": 1,
        "version": "0.1.27",
        "base_version": "0.1.26",
        "runtime_fingerprint": "sha256:" + ("cd" * 32),
        "runtime_fingerprint_algo": "path-size-v1",
        "files": [{"path": "bridge/big.bin", "sha256": digest, "size": len(blob)}],
        "deleted": [],
        "post_install": [],
    }
    with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("logic-manifest.json", json.dumps(manifest))
        zf.writestr("bridge/big.bin", blob)
    # compressed may be << 1MiB; force uncompressed_max tiny
    errs = verify_logic_zip(zpath, hard_max=10 * 1024 * 1024, uncompressed_max=1000)
    assert any("uncompressed" in e for e in errs), errs


def test_n2_verify_rejects_ads_name(tmp_path: Path) -> None:
    empty_sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    zpath = tmp_path / "ads.zip"
    manifest = {
        "schema_version": 1,
        "version": "0.1.27",
        "base_version": "0.1.26",
        "runtime_fingerprint": "sha256:" + ("ef" * 32),
        "runtime_fingerprint_algo": "path-size-v1",
        "files": [{"path": "VERSION", "sha256": empty_sha, "size": 0}],
        "deleted": [],
        "post_install": [],
    }
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("logic-manifest.json", json.dumps(manifest))
        zf.writestr("VERSION", b"")
        zf.writestr("bridge/foo:ADS", b"x")
    errs = verify_logic_zip(zpath)
    assert any("небезопас" in e for e in errs), errs
