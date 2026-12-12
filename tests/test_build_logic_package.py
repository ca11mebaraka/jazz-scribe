"""Сборка logic-пакета: delta, forbidden roots, empty, size gate, sha/size verify."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import zipfile
from pathlib import Path

import pytest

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

build_delta = _build.build_delta
build_logic_package = _build.build_logic_package
collect_logic_file_map = _build.collect_logic_file_map
is_logic_eligible = _build.is_logic_eligible
is_safe_rel_path = _build.is_safe_rel_path
validate_manifest_dict = _build.validate_manifest_dict
verify_logic_zip = _verify.verify_logic_zip
LOGIC_HARD_MAX_BYTES = _build.LOGIC_HARD_MAX_BYTES
compute_runtime_fingerprint = _fp.compute_runtime_fingerprint
fingerprints_equal = _fp.fingerprints_equal


def _make_full_layout(root: Path, *, version: str = "0.1.27", bundle: str = "bundle-v1\n") -> None:
    (root / "runtime" / "python" / "Lib" / "site-packages" / "torch").mkdir(parents=True)
    (root / "runtime" / "python" / "Lib" / "site-packages" / "jazz_scribe").mkdir(parents=True)
    (root / "runtime" / "node").mkdir(parents=True)
    (root / "bridge" / "browser").mkdir(parents=True)
    (root / "scripts").mkdir(parents=True)
    (root / "models").mkdir(parents=True)
    (root / "meetings").mkdir(parents=True)
    (root / "logs").mkdir(parents=True)
    (root / "runtime" / "python" / "python.exe").write_bytes(b"PY")
    (root / "runtime" / "node" / "node.exe").write_bytes(b"NODE")
    (root / "runtime" / "python" / "Lib" / "site-packages" / "torch" / "x.py").write_text(
        "t\n", encoding="utf-8"
    )
    (
        root / "runtime" / "python" / "Lib" / "site-packages" / "jazz_scribe" / "__init__.py"
    ).write_text("__version__='x'\n", encoding="utf-8")
    (root / "bridge" / "browser" / "join_host.bundle.js").write_text(bundle, encoding="utf-8")
    (root / "jazz-scribe.cmd").write_text("@echo off\n", encoding="utf-8")
    (root / "VERSION").write_text(version, encoding="ascii")
    (root / "scripts" / "update-jazz-scribe.ps1").write_text("# updater\n", encoding="utf-8")
    (root / "models" / "manifest.json").write_text("{}\n", encoding="utf-8")
    (root / "models" / "weights.bin").write_bytes(b"WEIGHTS")
    (root / "meetings" / "note.md").write_text("meeting\n", encoding="utf-8")
    (root / "logs" / "app.log").write_text("log\n", encoding="utf-8")
    (root / ".env").write_text("SECRET=1\n", encoding="utf-8")


def test_is_safe_rel_path_rejects_absolute_and_nul() -> None:
    assert is_safe_rel_path("bridge/x.js")
    assert not is_safe_rel_path("/abs/path")
    assert not is_safe_rel_path("//unc/share")
    assert not is_safe_rel_path(r"C:\Windows\system32")
    assert not is_safe_rel_path("D:/temp/x")
    assert not is_safe_rel_path("../evil")
    assert not is_safe_rel_path("a/../../b")
    assert not is_safe_rel_path("bridge/\x00x.js")
    assert not is_safe_rel_path("")
    assert not is_safe_rel_path(".")


def test_forbidden_dirs_not_logic_eligible() -> None:
    for path in (
        "runtime/python/python.exe",
        "runtime/node/node.exe",
        "runtime/browser/chrome.exe",
        "models/weights.bin",
        "meetings/note.md",
        "logs/app.log",
        ".env",
        "logic-manifest.json",
    ):
        assert not is_logic_eligible(path), path


def test_config_glossaries_are_logic_eligible() -> None:
    assert is_logic_eligible("config/asr_glossary.toml")
    assert is_logic_eligible("config/glossaries/manifest.toml")
    assert is_logic_eligible("config/glossaries/builtin/00-core.toml")


def test_portable_docs_paths_are_logic_eligible() -> None:
    assert is_logic_eligible("docs/cli-options-ru.md")
    assert is_logic_eligible("docs/cli-options-en.md")
    assert is_logic_eligible("examples/mock-first-meeting/run.cmd")
    assert is_logic_eligible("config/jazz-scribe.toml.example")
    assert is_logic_eligible("config/selftest.toml")
    assert is_logic_eligible("packaging/required-portable-paths.toml")


def test_build_excludes_forbidden_user_and_runtime_paths(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    base = tmp_path / "base"
    _make_full_layout(out_dir, version="0.1.27", bundle="new\n")
    _make_full_layout(base, version="0.1.26", bundle="old\n")
    zpath = tmp_path / "logic.zip"
    manifest = build_logic_package(
        out_dir,
        version="0.1.27",
        base_version="0.1.26",
        out_zip=zpath,
        base_dir=base,
    )
    paths = {str(f["path"]).replace("\\", "/").lower() for f in manifest["files"]}
    assert not any(p.startswith("runtime/python/python") for p in paths)
    assert not any(p.startswith("runtime/node/") for p in paths)
    assert not any(p.startswith("meetings/") for p in paths)
    assert not any(p.startswith("logs/") for p in paths)
    assert ".env" not in paths
    assert not any("weights" in p for p in paths)
    with zipfile.ZipFile(zpath) as zf:
        names = [n.replace("\\", "/").lower() for n in zf.namelist()]
    assert not any(
        n.startswith(("meetings/", "logs/", "runtime/node/", "runtime/browser/"))
        or n == ".env"
        or "weights" in n
        for n in names
        if n != "logic-manifest.json"
    )
    assert verify_logic_zip(zpath, expect_version="0.1.27") == []


def test_build_delta_detects_changed_and_deleted(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    base = tmp_path / "base"
    _make_full_layout(out_dir, version="0.1.27", bundle="new\n")
    _make_full_layout(base, version="0.1.26", bundle="old\n")
    (base / "bridge" / "obsolete.js").write_text("bye\n", encoding="utf-8")
    cur = collect_logic_file_map(out_dir)
    prev = collect_logic_file_map(base)
    files, deleted = build_delta(cur, prev)
    file_paths = {str(f["path"]) for f in files}
    assert any("join_host.bundle.js" in p for p in file_paths)
    assert any(p.lower() == "version" for p in file_paths)
    assert "bridge/obsolete.js" in deleted


def test_validate_rejects_empty_delta() -> None:
    errs = validate_manifest_dict(
        {
            "schema_version": 1,
            "version": "0.1.27",
            "base_version": "0.1.26",
            "runtime_fingerprint": "sha256:" + ("ab" * 32),
            "runtime_fingerprint_algo": "path-size-v1",
            "files": [],
            "deleted": [],
            "post_install": [],
        }
    )
    assert any("пустой logic-пакет" in e for e in errs)


def test_validate_rejects_path_traversal_and_overlap() -> None:
    errs = validate_manifest_dict(
        {
            "schema_version": 1,
            "version": "0.1.27",
            "base_version": "0.1.26",
            "runtime_fingerprint": "sha256:" + ("cd" * 32),
            "runtime_fingerprint_algo": "path-size-v1",
            "files": [
                {
                    "path": "../evil.js",
                    "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                    "size": 0,
                }
            ],
            "deleted": ["../evil.js"],
            "post_install": [],
        }
    )
    assert any("небезопас" in e for e in errs)


def test_validate_rejects_nonempty_post_install() -> None:
    errs = validate_manifest_dict(
        {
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
            "post_install": ["echo bad"],
        }
    )
    assert any("post_install" in e for e in errs)


def test_identical_trees_yield_logic_empty(tmp_path: Path) -> None:
    """Q6: идентичное logic-дерево → LOGIC_EMPTY, не VERSION-only пакет."""
    out_dir = tmp_path / "out"
    base = tmp_path / "base"
    _make_full_layout(out_dir, version="0.1.27", bundle="same\n")
    _make_full_layout(base, version="0.1.27", bundle="same\n")
    zpath = tmp_path / "logic.zip"
    with pytest.raises(ValueError, match="LOGIC_EMPTY"):
        build_logic_package(
            out_dir,
            version="0.1.27",
            base_version="0.1.26",
            out_zip=zpath,
            base_dir=base,
        )
    assert not zpath.exists()


def test_build_hard_max_rejects_oversized_zip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out_dir = tmp_path / "out"
    base = tmp_path / "base"
    _make_full_layout(out_dir, version="0.1.27", bundle="x" * 200)
    _make_full_layout(base, version="0.1.26", bundle="old")
    monkeypatch.setattr(_build, "LOGIC_HARD_MAX_BYTES", 50)
    with pytest.raises(ValueError, match="превышает лимит"):
        build_logic_package(
            out_dir,
            version="0.1.27",
            base_version="0.1.26",
            out_zip=tmp_path / "huge.zip",
            base_dir=base,
        )
    assert not (tmp_path / "huge.zip").exists()


def test_verify_rejects_wrong_sha256(tmp_path: Path) -> None:
    data = b"hello-logic"
    zpath = tmp_path / "bad-sha.zip"
    manifest = {
        "schema_version": 1,
        "version": "0.1.27",
        "base_version": "0.1.26",
        "runtime_fingerprint": "sha256:" + ("11" * 32),
        "runtime_fingerprint_algo": "path-size-v1",
        "files": [
            {
                "path": "VERSION",
                "sha256": "00" * 32,
                "size": len(data),
            }
        ],
        "deleted": [],
        "post_install": [],
    }
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("logic-manifest.json", json.dumps(manifest))
        zf.writestr("VERSION", data)
    errs = verify_logic_zip(zpath)
    assert any("sha256 mismatch" in e for e in errs)


def test_verify_rejects_wrong_size(tmp_path: Path) -> None:
    data = b"hello-logic"
    zpath = tmp_path / "bad-size.zip"
    manifest = {
        "schema_version": 1,
        "version": "0.1.27",
        "base_version": "0.1.26",
        "runtime_fingerprint": "sha256:" + ("22" * 32),
        "runtime_fingerprint_algo": "path-size-v1",
        "files": [
            {
                "path": "VERSION",
                "sha256": hashlib.sha256(data).hexdigest(),
                "size": 9999,
            }
        ],
        "deleted": [],
        "post_install": [],
    }
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("logic-manifest.json", json.dumps(manifest))
        zf.writestr("VERSION", data)
    errs = verify_logic_zip(zpath)
    assert any("size mismatch" in e for e in errs)


def test_verify_rejects_forbidden_payloads(tmp_path: Path) -> None:
    cases = [
        ("meetings/x.md", b"m"),
        ("logs/a.log", b"l"),
        (".env", b"S"),
        ("models/weights.bin", b"W"),
        ("runtime/node/node.exe", b"N"),
    ]
    for path, data in cases:
        zpath = tmp_path / (path.replace("/", "_") + ".zip")
        manifest = {
            "schema_version": 1,
            "version": "0.1.27",
            "base_version": "0.1.26",
            "runtime_fingerprint": "sha256:" + ("33" * 32),
            "runtime_fingerprint_algo": "path-size-v1",
            "files": [
                {
                    "path": path,
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "size": len(data),
                }
            ],
            "deleted": [],
            "post_install": [],
        }
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("logic-manifest.json", json.dumps(manifest))
            zf.writestr(path, data)
        errs = verify_logic_zip(zpath)
        assert errs, f"expected errors for {path}"
        assert any(
            "запрещ" in e or "logic-eligible" in e or "небезопас" in e for e in errs
        ), (path, errs)


def test_verify_hard_max_default_is_32_mib() -> None:
    assert LOGIC_HARD_MAX_BYTES == 32 * 1024 * 1024


def test_fingerprint_stable_across_builds_same_runtime(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    base = tmp_path / "base"
    _make_full_layout(out_dir, version="0.1.27", bundle="new\n")
    _make_full_layout(base, version="0.1.26", bundle="old\n")
    # overlay change must not affect fingerprint used in manifest
    pkg = out_dir / "runtime" / "python" / "Lib" / "site-packages" / "jazz_scribe"
    (pkg / "new_mod.py").write_text("print('x')\n", encoding="utf-8")
    zpath = tmp_path / "logic.zip"
    manifest = build_logic_package(
        out_dir,
        version="0.1.27",
        base_version="0.1.26",
        out_zip=zpath,
        base_dir=base,
    )
    fp_out = compute_runtime_fingerprint(out_dir)["runtime_fingerprint"]
    fp_base = compute_runtime_fingerprint(base)["runtime_fingerprint"]
    assert fingerprints_equal(fp_out, fp_base)
    assert fingerprints_equal(str(manifest["runtime_fingerprint"]), str(fp_out))


def test_cli_empty_delta_exit_code_via_validate() -> None:
    """LOGIC_EMPTY сигналится validate; CLI возвращает 2 (см. main)."""
    # Прямой вызов build_delta пустой → validate в build форсит VERSION, поэтому
    # пустой пакет достигается только через validate_manifest_dict / ручной zip.
    errs = validate_manifest_dict(
        {
            "schema_version": 1,
            "version": "0.1.27",
            "base_version": "0.1.26",
            "runtime_fingerprint": "sha256:" + ("44" * 32),
            "runtime_fingerprint_algo": "path-size-v1",
            "files": [],
            "deleted": [],
            "post_install": [],
        }
    )
    assert any("пустой logic-пакет" in e for e in errs)
    src = (_SCRIPTS / "build_logic_package.py").read_text(encoding="utf-8")
    assert "LOGIC_EMPTY:" in src
    assert "return 2" in src


def test_cli_logic_empty_removes_stale_out_zip(tmp_path: Path) -> None:
    """LOGIC_EMPTY: CLI exit 2 и удаляет уже лежащий out-zip (защита от stale publish)."""
    out_dir = tmp_path / "out"
    base = tmp_path / "base"
    _make_full_layout(out_dir, version="0.1.27", bundle="same\n")
    _make_full_layout(base, version="0.1.27", bundle="same\n")
    zpath = tmp_path / "stale-logic.zip"
    zpath.write_bytes(b"stale-zip-bytes")
    assert zpath.is_file()
    code = _build.main(
        [
            "--out-dir",
            str(out_dir),
            "--version",
            "0.1.27",
            "--base-version",
            "0.1.26",
            "--out-zip",
            str(zpath),
            "--base-dir",
            str(base),
            "--skip-fingerprint-file",
        ]
    )
    assert code == 2
    assert not zpath.exists()


def test_package_windows_removes_logic_zip_on_empty_exit() -> None:
    """Packager зеркалит удаление stale logic-zip при exit 2 от build_logic_package."""
    text = (_SCRIPTS / "package-windows.ps1").read_text(encoding="utf-8")
    assert "logicExit -eq 2" in text
    assert "Remove-Item -LiteralPath $LogicZipPath" in text


def test_b1_validate_rejects_protected_deleted_paths() -> None:
    is_protected = _build.is_protected_install_path
    for path in (
        ".env",
        "meetings/secret.md",
        "logs/app.log",
        "models/weights.bin",
        "runtime/python/python.exe",
        "runtime/node/node.exe",
        "runtime/browser/chrome.exe",
    ):
        assert is_protected(path), path
        doc = {
            "schema_version": 1,
            "version": "0.1.27",
            "base_version": "0.1.26",
            "runtime_fingerprint": "sha256:" + ("ab" * 32),
            "runtime_fingerprint_algo": "path-size-v1",
            "files": [
                {
                    "path": "VERSION",
                    "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                    "size": 0,
                }
            ],
            "deleted": [path],
            "post_install": [],
        }
        errs = validate_manifest_dict(doc)
        assert any("deleted" in e for e in errs), (path, errs)


def test_n2_is_safe_rel_path_rejects_ads_reserved_trailing() -> None:
    assert is_safe_rel_path("bridge/ok.js")
    assert not is_safe_rel_path("bridge/foo:ADS")
    assert not is_safe_rel_path("CON")
    assert not is_safe_rel_path("NUL")
    assert not is_safe_rel_path("com1.txt")
    assert not is_safe_rel_path("bridge/foo.")
    assert not is_safe_rel_path("bridge/foo ")
