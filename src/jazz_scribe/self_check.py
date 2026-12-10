"""Portable install smoke checks (M4 / ADR-0004)."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from jazz_scribe import __version__
from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.fs_security import restrict_dir, restrict_file


@dataclass(slots=True)
class SelfCheckResult:
    ok: bool
    checks: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def resolve_app_home(explicit: Path | None = None) -> Path:
    if explicit is not None:
        return explicit.resolve()
    env = os.environ.get("JAZZ_SCRIBE_HOME")
    if env:
        return Path(env).resolve()
    return Path.cwd().resolve()


def _check_mock_asr(result: SelfCheckResult) -> None:
    try:
        engine = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
        result.checks.append(f"asr mock engine={engine.name}")
    except Exception as exc:  # noqa: BLE001 — surface any bootstrap failure
        result.failures.append(f"asr mock failed: {exc}")


def _check_asr_extras(home: Path, result: SelfCheckResult) -> None:
    from jazz_scribe.asr_deps import (
        faster_whisper_status,
        gigaam_status,
        looks_like_portable_home,
        portable_gigaam_hint,
        portable_install_hint,
    )

    fw_ok, fw_info = faster_whisper_status()
    if fw_ok:
        result.checks.append(f"asr-whisper faster_whisper={fw_info}")
    elif looks_like_portable_home(home):
        result.failures.append(
            "faster-whisper missing in portable runtime - live ASR will fail. "
            + portable_install_hint()
        )
    else:
        result.warnings.append(
            "faster-whisper not installed (optional in source checkout; "
            "portable zip must ship it)"
        )

    ga_ok, ga_info = gigaam_status(home)
    allow_flag = os.environ.get("JAZZ_SCRIBE_ALLOW_MISSING_GIGAAM", "").strip().lower()
    allow_missing_gigaam = allow_flag in {"1", "true", "yes"}
    if ga_ok:
        result.checks.append(f"asr-gigaam gigaam={ga_info}")
    elif looks_like_portable_home(home) and not allow_missing_gigaam:
        result.failures.append(
            "gigaam unusable in portable runtime - RU auto cannot use GigaAM. "
            + portable_gigaam_hint()
            + f" Cause: {ga_info}"
        )
    else:
        result.warnings.append(
            "gigaam not installed (optional in source checkout / CI Whisper-only smoke; "
            "portable zip v0.1.21+ must ship it for RU default)"
        )

    # ABI / companion imports: mirror package-windows.ps1 Test-PortableAsrImports.
    # Only enforce hard failures in portable homes (dev checkouts may lack torch).
    require_gigaam_stack = bool(ga_ok) or (
        looks_like_portable_home(home) and not allow_missing_gigaam
    )
    if fw_ok or require_gigaam_stack:
        from jazz_scribe.asr_deps import portable_asr_abi_status

        abi_ok, abi_checks, abi_fails = portable_asr_abi_status(
            require_gigaam=require_gigaam_stack and (ga_ok or looks_like_portable_home(home))
        )
        result.checks.extend(abi_checks)
        if looks_like_portable_home(home) or ga_ok:
            result.failures.extend(abi_fails)
        elif not abi_ok:
            result.warnings.extend(abi_fails)


def _check_bridge_and_manifests(home: Path, result: SelfCheckResult) -> Path:
    from jazz_scribe.asr_deps import looks_like_portable_home

    bridge = home / "bridge"
    bridge_pkg = bridge / "package.json"
    bundle = bridge / "browser" / "join_host.bundle.js"
    if bundle.is_file():
        result.checks.append("bridge browser bundle present")
    elif looks_like_portable_home(home):
        result.warnings.append(
            "bridge/browser/join_host.bundle.js missing (live needs npm run build:browser)"
        )

    if bridge_pkg.is_file():
        result.checks.append("bridge/package.json present")
    else:
        result.failures.append(f"missing bridge package: {bridge_pkg}")

    manifest = home / "models" / "manifest.json"
    packaging_manifest = home / "packaging" / "models.manifest.json"
    if manifest.is_file():
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
            profiles = sorted((data.get("profiles") or {}).keys())
            result.checks.append(f"models manifest ok profiles={profiles}")
        except json.JSONDecodeError as exc:
            result.failures.append(f"models/manifest.json invalid: {exc}")
    elif packaging_manifest.is_file():
        result.checks.append("packaging/models.manifest.json present (models/ empty until fetch)")
    else:
        result.warnings.append("no models manifest yet (ok for source checkout before package)")
    return bridge


def _check_writable_dirs(home: Path, result: SelfCheckResult) -> None:
    from jazz_scribe.errors_ru import path_not_writable

    for name in ("meetings", "logs", "models"):
        path = home / name
        try:
            path.mkdir(parents=True, exist_ok=True)
            restrict_dir(path)
            probe = path / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            restrict_file(probe)
            probe.unlink(missing_ok=True)
            result.checks.append(f"writable {name}/")
        except OSError as exc:
            result.failures.append(path_not_writable(str(path), exc).format())


def _check_node_and_live_runtime(home: Path, bridge: Path, result: SelfCheckResult) -> None:
    from jazz_scribe.asr_deps import looks_like_portable_home
    from jazz_scribe.selftest.dual_join import (
        live_runtime_hints,
        prebuilt_spike_bundle,
        resolve_node_exe,
    )

    node_path = resolve_node_exe(home)
    if node_path is not None:
        result.checks.append(f"node={node_path}")
    elif looks_like_portable_home(home):
        expected = (
            r"runtime\node\node.exe"
            if sys.platform == "win32"
            else "runtime/node/node"
        )
        result.failures.append(
            f"Node missing for live/bridge (expected {expected} in portable layout)"
        )
    else:
        result.warnings.append("node not found (bridge launch needs portable or system Node)")

    for line in live_runtime_hints(home):
        lower = line.lower()
        if "missing" in lower or "pruned" in lower:
            if looks_like_portable_home(home) or "node missing" in lower:
                result.failures.append(line)
            else:
                result.warnings.append(line)
        elif line.startswith("live selftest: node="):
            continue
        else:
            result.checks.append(line)

    if looks_like_portable_home(home) and not prebuilt_spike_bundle(bridge).is_file():
        if not any("selftest_audio_spike_host.esm.js" in f for f in result.failures):
            result.failures.append(
                "live selftest: missing bridge/scripts/selftest_audio_spike_host.esm.js"
            )

    runtime_py = home / "runtime" / "python" / "python.exe"
    if runtime_py.is_file():
        result.checks.append("portable python under runtime/python")
    elif (home / "runtime" / "python").is_dir():
        result.checks.append("runtime/python present")


def run_self_check(*, app_home: Path | None = None) -> SelfCheckResult:
    home = resolve_app_home(app_home)
    result = SelfCheckResult(ok=True)
    result.checks.append(f"app_home={home}")
    result.checks.append(f"jazz-scribe {__version__}")
    result.checks.append(f"python {sys.version.split()[0]} ok")

    _check_mock_asr(result)
    _check_asr_extras(home, result)
    bridge = _check_bridge_and_manifests(home, result)
    _check_writable_dirs(home, result)
    _append_windows_resilience_checks(home, result)
    _check_node_and_live_runtime(home, bridge, result)

    result.ok = not result.failures
    return result


def _append_windows_resilience_checks(home: Path, result: SelfCheckResult) -> None:
    """Static/emulator checks: Cyrillic paths, cp1252, Chromium/AV, write rights."""
    from jazz_scribe.errors_ru import (
        chromium_missing,
        cp1252_console,
        cyrillic_path_ok,
        path_not_writable,
    )

    # 1) Cyrillic + spaces path writability under meetings/
    cyr_root = home / "meetings" / "Встреча тест" / "сессия 1"
    try:
        cyr_root.mkdir(parents=True, exist_ok=True)
        probe = cyr_root / "probe-кириллица.txt"
        probe.write_text("ок ✓", encoding="utf-8")
        roundtrip = probe.read_text(encoding="utf-8")
        probe.unlink(missing_ok=True)
        # Best-effort cleanup of empty dirs (ignore if not empty).
        try:
            cyr_root.rmdir()
            cyr_root.parent.rmdir()
        except OSError:
            pass
        if "ок" not in roundtrip:
            result.warnings.append("кириллический путь: запись прошла, но чтение неожиданно")
        else:
            result.checks.append(cyrillic_path_ok().message)
    except OSError as exc:
        result.failures.append(path_not_writable(str(cyr_root), exc).format())

    # 2) Console encoding hint (cp1252 typical on stock Windows cmd).
    enc = (getattr(sys.stdout, "encoding", None) or "").casefold().replace("-", "")
    io_enc = os.environ.get("PYTHONIOENCODING", "").upper()
    utf8_env = bool(os.environ.get("PYTHONUTF8") or io_enc.startswith("UTF"))
    if enc and not enc.startswith("utf") and not utf8_env:
        result.warnings.append(cp1252_console().format())
    else:
        result.checks.append(
            f"console encoding={getattr(sys.stdout, 'encoding', None) or 'unknown'} "
            f"(PYTHONUTF8={'1' if os.environ.get('PYTHONUTF8') else '0'})"
        )

    # 2b) Long path probe — Windows only (MAX_PATH≈260 / LongPathsEnabled).
    # On darwin/linux this WARN was a false positive (macOS self-check noise).
    if sys.platform == "win32":
        try:
            from jazz_scribe.win_path import ensure_artifact_path, ensure_dir

            pad = "д" * 40
            logical_root = home / "meetings" / ("длинный-путь-" + pad) / ("вложенность-" + pad)
            logical = logical_root / ("файл-" + pad + ".txt")
            path_len = len(str(logical))
            long_root = ensure_artifact_path(logical_root)
            ensure_dir(long_root)
            long_probe = ensure_artifact_path(logical)
            long_probe.write_text("длинный путь ok", encoding="utf-8")
            _ = long_probe.read_text(encoding="utf-8")
            long_probe.unlink(missing_ok=True)
            try:
                long_root.rmdir()
                long_root.parent.rmdir()
            except OSError:
                pass
            result.checks.append(f"long path probe ok (~{path_len} chars)")
            if path_len >= 240:
                result.warnings.append(
                    "путь установки близок к лимиту Windows (~260). "
                    "Распакуйте zip ближе к корню диска (например C:\\jazz-scribe)."
                )
        except OSError as exc:
            result.warnings.append(
                "длинный путь: запись не удалась "
                f"({exc}). Включите LongPathsEnabled или используйте короткий каталог "
                r"(C:\jazz-scribe), без глубокой вложенности."
            )

    # 3) Chromium presence / antivirus quarantine heuristic under runtime/browser.
    browser_dir = home / "runtime" / "browser"
    chrome_markers: list[Path] = []
    if browser_dir.is_dir():
        try:
            from jazz_scribe.live import find_chromium_markers

            chrome_markers = find_chromium_markers(browser_dir)
        except OSError as exc:
            result.warnings.append(
                chromium_missing(str(browser_dir)).format() + f" ({exc})"
            )
            chrome_markers = []
    if chrome_markers:
        result.checks.append(f"chromium present: {chrome_markers[0]}")
        # Quarantine / zero-byte binary hint (AV sometimes leaves stubs).
        try:
            size = chrome_markers[0].stat().st_size
            if size < 1024:
                result.warnings.append(
                    chromium_missing(str(chrome_markers[0])).format()
                    + " (файл слишком маленький — проверьте карантин антивируса)"
                )
        except OSError as exc:
            result.warnings.append(
                chromium_missing(str(chrome_markers[0])).format() + f" ({exc})"
            )
    elif (home / "runtime").is_dir() or (
        home / "bridge" / "node_modules" / "playwright-core"
    ).is_dir():
        # Portable / live layout expected Chromium; missing → warn with AV hint.
        result.warnings.append(chromium_missing(str(browser_dir)).format())
    else:
        result.checks.append(
            "chromium check skipped (no runtime/ layout; OK for source checkout)"
        )

    # 4) Non-admin expectation: refuse to treat Program Files as app home.
    home_s = str(home).replace("/", "\\").casefold()
    if "program files" in home_s or home_s.startswith("c:\\windows"):
        result.failures.append(
            path_not_writable(
                str(home),
                PermissionError("app home under Program Files / Windows — admin trap"),
            ).format()
        )
    else:
        result.checks.append("app home outside Program Files (no admin required)")


def format_report(result: SelfCheckResult) -> str:
    lines = ["jazz-scribe self-check", ""]
    for item in result.checks:
        lines.append(f"  OK  {item}")
    for item in result.warnings:
        lines.append(f" WARN {item}")
    for item in result.failures:
        lines.append(f" FAIL {item}")
    lines.append("")
    lines.append("PASS" if result.ok else "FAIL")
    return "\n".join(lines)
