"""Тесты path-size-v1 (scripts/runtime_fingerprint.py)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _ROOT / "scripts"
_SPEC = importlib.util.spec_from_file_location(
    "runtime_fingerprint",
    _SCRIPTS / "runtime_fingerprint.py",
)
assert _SPEC and _SPEC.loader
_mod = importlib.util.module_from_spec(_SPEC)
sys.modules["runtime_fingerprint"] = _mod
_SPEC.loader.exec_module(_mod)

ALGO_ID = _mod.ALGO_ID
RuntimeFingerprintError = _mod.RuntimeFingerprintError
collect_path_size_pairs = _mod.collect_path_size_pairs
collect_path_size_pairs_from_zip = _mod.collect_path_size_pairs_from_zip
compute_runtime_fingerprint = _mod.compute_runtime_fingerprint
compute_runtime_fingerprint_from_zip = _mod.compute_runtime_fingerprint_from_zip
diff_path_size_pairs = _mod.diff_path_size_pairs
fingerprints_equal = _mod.fingerprints_equal
format_runtime_fingerprint_file = _mod.format_runtime_fingerprint_file
is_product_overlay_path = _mod.is_product_overlay_path
normalize_fingerprint_value = _mod.normalize_fingerprint_value
normalize_rel_path = _mod.normalize_rel_path
parse_runtime_fingerprint_file = _mod.parse_runtime_fingerprint_file
should_include_path = _mod.should_include_path
sync_runtime_fingerprint_from_zip = _mod.sync_runtime_fingerprint_from_zip
write_runtime_fingerprint_file = _mod.write_runtime_fingerprint_file


def test_normalize_rel_path_lowercase_and_slashes() -> None:
    assert normalize_rel_path(r"Runtime\Python\Lib\Foo.DLL") == "runtime/python/lib/foo.dll"
    assert normalize_rel_path("./runtime/node/node.exe") == "runtime/node/node.exe"


def test_product_overlay_excluded() -> None:
    assert is_product_overlay_path(
        "runtime/python/lib/site-packages/jazz_scribe/__init__.py"
    )
    assert is_product_overlay_path(
        "runtime/python/lib/site-packages/jazz_scribe-0.1.26.dist-info/metadata"
    )
    assert not is_product_overlay_path(
        "runtime/python/lib/site-packages/torch/__init__.py"
    )
    assert not should_include_path(
        "runtime/python/lib/site-packages/jazz_scribe/cli.py"
    )
    assert should_include_path("runtime/python/lib/site-packages/torch/__init__.py")
    assert not should_include_path("runtime/browser/chrome.exe")


def test_fingerprint_stable_and_order_independent_layout(tmp_path: Path) -> None:
    root = tmp_path / "install"
    (root / "runtime" / "python").mkdir(parents=True)
    (root / "runtime" / "node").mkdir(parents=True)
    (root / "runtime" / "python" / "python.exe").write_bytes(b"py")
    (root / "runtime" / "node" / "node.exe").write_bytes(b"node-bin")
    # product overlay — не должен влиять
    pkg = root / "runtime" / "python" / "Lib" / "site-packages" / "jazz_scribe"
    pkg.mkdir(parents=True)
    (pkg / "x.py").write_text("print(1)\n", encoding="utf-8")

    a = compute_runtime_fingerprint(root)
    assert a["algo"] == ALGO_ID
    assert str(a["runtime_fingerprint"]).startswith("sha256:")
    assert a["file_count"] == 2

    # Добавление overlay не меняет fingerprint
    (pkg / "y.py").write_text("print(2)\n", encoding="utf-8")
    b = compute_runtime_fingerprint(root)
    assert fingerprints_equal(
        str(a["runtime_fingerprint"]), str(b["runtime_fingerprint"])
    )

    # Смена size рантайма меняет fingerprint
    (root / "runtime" / "python" / "python.exe").write_bytes(b"python!!")
    c = compute_runtime_fingerprint(root)
    assert not fingerprints_equal(
        str(a["runtime_fingerprint"]), str(c["runtime_fingerprint"])
    )


def test_fingerprint_file_roundtrip(tmp_path: Path) -> None:
    root = tmp_path / "inst"
    (root / "runtime" / "python").mkdir(parents=True)
    (root / "runtime" / "python" / "a.dll").write_bytes(b"abc")
    path = write_runtime_fingerprint_file(root)
    text = path.read_text(encoding="ascii")
    algo, fp = parse_runtime_fingerprint_file(text)
    assert algo == ALGO_ID
    assert fingerprints_equal(fp, compute_runtime_fingerprint(root)["runtime_fingerprint"])
    assert format_runtime_fingerprint_file(fp).startswith(ALGO_ID)


def test_normalize_fingerprint_value() -> None:
    hx = "a" * 64
    assert normalize_fingerprint_value(hx) == f"sha256:{hx}"
    assert normalize_fingerprint_value(f"SHA256:{hx.upper()}") == f"sha256:{hx}"
    try:
        normalize_fingerprint_value("nope")
    except RuntimeFingerprintError:
        pass
    else:
        raise AssertionError("expected error")


def test_symlink_rejected(tmp_path: Path) -> None:
    root = tmp_path / "inst"
    py = root / "runtime" / "python"
    py.mkdir(parents=True)
    target = py / "real.bin"
    target.write_bytes(b"x")
    link = py / "link.bin"
    try:
        link.symlink_to(target)
    except OSError:
        # FS без symlink — пропускаем
        return
    try:
        collect_path_size_pairs(root)
    except RuntimeFingerprintError as exc:
        assert "symlink" in str(exc).lower() or "reparse" in str(exc).lower()
    else:
        raise AssertionError("expected symlink error")


def test_dist_info_and_editable_overlay_excluded() -> None:
    assert is_product_overlay_path(
        "runtime/python/lib/site-packages/jazz_scribe-0.1.27.dist-info/RECORD"
    )
    assert is_product_overlay_path(
        "runtime/python/lib/site-packages/__editable__.jazz_scribe-0.1.27.pth"
    )
    assert not should_include_path(
        "runtime/python/lib/site-packages/jazz_scribe-0.1.27.dist-info/METADATA"
    )


def test_fingerprint_ignores_file_order_on_disk(tmp_path: Path) -> None:
    a = tmp_path / "a"
    b = tmp_path / "b"
    for root, names in (
        (a, ("zzz.bin", "aaa.bin")),
        (b, ("aaa.bin", "zzz.bin")),
    ):
        (root / "runtime" / "python").mkdir(parents=True)
        (root / "runtime" / "node").mkdir(parents=True)
        for name, payload in zip(names, (b"one", b"two"), strict=True):
            (root / "runtime" / "python" / name).write_bytes(payload)
        (root / "runtime" / "node" / "node.exe").write_bytes(b"node")
    fa = compute_runtime_fingerprint(a)
    fb = compute_runtime_fingerprint(b)
    assert fingerprints_equal(
        str(fa["runtime_fingerprint"]), str(fb["runtime_fingerprint"])
    )


def test_foreign_fingerprint_not_equal() -> None:
    left = "sha256:" + ("ab" * 32)
    right = "sha256:" + ("cd" * 32)
    assert not fingerprints_equal(left, right)
    assert fingerprints_equal(left, ("AB" * 32))


def test_fingerprint_from_zip_matches_directory_when_sets_equal(tmp_path: Path) -> None:
    import zipfile

    root = tmp_path / "inst"
    (root / "runtime" / "python").mkdir(parents=True)
    (root / "runtime" / "node").mkdir(parents=True)
    (root / "runtime" / "python" / "a.dll").write_bytes(b"abc")
    (root / "runtime" / "node" / "node.exe").write_bytes(b"node")
    (root / "bridge" / "x.js").parent.mkdir(parents=True, exist_ok=True)
    (root / "bridge" / "x.js").write_text("code\n", encoding="utf-8")

    zpath = tmp_path / "full.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        for abs_path in root.rglob("*"):
            if abs_path.is_file():
                zf.write(abs_path, arcname=abs_path.relative_to(root).as_posix())

    dir_info = compute_runtime_fingerprint(root)
    zip_info = compute_runtime_fingerprint_from_zip(zpath)
    assert fingerprints_equal(
        str(dir_info["runtime_fingerprint"]), str(zip_info["runtime_fingerprint"])
    )
    assert dir_info["file_count"] == zip_info["file_count"] == 2
    assert collect_path_size_pairs_from_zip(zpath) == collect_path_size_pairs(root)


def test_diff_path_size_pairs_reports_changes() -> None:
    base = [("runtime/python/a.dll", 10), ("runtime/python/b.dll", 20)]
    cur = [("runtime/python/a.dll", 11), ("runtime/python/c.dll", 5)]
    diff = diff_path_size_pairs(base, cur)
    assert diff["only_in_base"] == ["runtime/python/b.dll"]
    assert diff["only_in_current"] == ["runtime/python/c.dll"]
    assert diff["size_changed"] == [("runtime/python/a.dll", 10, 11)]


def test_sync_runtime_fingerprint_from_zip_updates_layout_and_zip(tmp_path: Path) -> None:
    import zipfile

    root = tmp_path / "layout"
    (root / "runtime" / "python").mkdir(parents=True)
    (root / "runtime" / "python" / "x.bin").write_bytes(b"xx")
    zpath = tmp_path / "full.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.write(
            root / "runtime" / "python" / "x.bin",
            arcname="runtime/python/x.bin",
        )
        zf.writestr("RUNTIME_FINGERPRINT", "path-size-v1\n" + ("0" * 64) + "\n")

    info = sync_runtime_fingerprint_from_zip(zpath, layout_dir=root, update_zip=True)
    fp = str(info["runtime_fingerprint"])
    text = (root / "RUNTIME_FINGERPRINT").read_text(encoding="ascii")
    assert fp in text
    with zipfile.ZipFile(zpath) as zf:
        ztext = zf.read("RUNTIME_FINGERPRINT").decode("ascii")
    assert fp in ztext
    zip_again = compute_runtime_fingerprint_from_zip(zpath)["runtime_fingerprint"]
    assert fingerprints_equal(fp, zip_again)
