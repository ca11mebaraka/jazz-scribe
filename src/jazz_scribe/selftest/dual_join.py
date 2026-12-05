"""Dual-join harness wrapper (createRoom + two contexts). Live needs JAZZ_SDK_KEY."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jazz_scribe.dotenv_util import load_dotenv
from jazz_scribe.self_check import resolve_app_home
from jazz_scribe.selftest.roles import SCRIBE_DISPLAY_NAME, SPEAKER_DISPLAY_NAME

_SECRET_KEYS = (
    "password",
    "token",
    "sdkkey",
    "sdk_key",
    "secret",
    "authorization",
    "api_key",
    "apikey",
    "psw",
)


def scrub_secrets(obj: Any) -> Any:
    if isinstance(obj, list):
        return [scrub_secrets(x) for x in obj]
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            key = str(k).lower().replace("-", "_")
            if any(s in key for s in _SECRET_KEYS):
                out[f"{k}_present"] = bool(v)
                if isinstance(v, str):
                    out[f"{k}_length"] = len(v)
                continue
            out[k] = scrub_secrets(v)
        return out
    return obj


@dataclass(frozen=True)
class DualJoinResult:
    ok: bool
    roster_names: list[str]
    room_created: bool
    raw: dict[str, Any]
    exit_code: int


def bridge_root(app_home: Path | None = None) -> Path:
    home = resolve_app_home(app_home)
    portable = home / "bridge"
    if portable.is_dir():
        return portable
    # Source checkout fallback: repo/bridge next to src/
    repo_bridge = Path(__file__).resolve().parents[3] / "bridge"
    if repo_bridge.is_dir():
        return repo_bridge
    return portable


def dual_join_script(bridge: Path) -> Path:
    return bridge / "scripts" / "run_selftest_dual_join.mjs"


def prebuilt_spike_bundle(bridge: Path) -> Path:
    return bridge / "scripts" / "selftest_audio_spike_host.esm.js"


def parse_dual_join_stdout(stdout: str) -> dict[str, Any]:
    text = stdout.strip()
    if not text:
        return {"ok": False, "fatal": "empty dual-join stdout"}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        for line in reversed(text.splitlines()):
            line = line.strip()
            if line.startswith("{"):
                try:
                    return json.loads(line)
                except json.JSONDecodeError:
                    continue
    return {"ok": False, "fatal": "no JSON in dual-join stdout"}


def roster_has_disclosure(names: list[str]) -> bool:
    norm = {n.casefold() for n in names}
    return SPEAKER_DISPLAY_NAME.casefold() in norm and SCRIBE_DISPLAY_NAME.casefold() in norm


def _find_chromium(home: Path) -> Path | None:
    browser_dir = home / "runtime" / "browser"
    if not browser_dir.is_dir():
        return None
    for name in ("chrome.exe", "chrome", "chromium", "chromium.exe"):
        hits = list(browser_dir.rglob(name))
        if hits:
            return hits[0]
    return None


def resolve_node_exe(home: Path) -> Path | None:
    """Portable node first, then PATH (including ``node.cmd`` via ``shutil.which``)."""
    candidates = (
        home / "runtime" / "node" / "node.exe",
        home / "runtime" / "node" / "node",
        home / "runtime" / "node" / "bin" / "node",
    )
    for cand in candidates:
        if cand.is_file():
            return cand
    which = shutil.which("node")
    if which:
        return Path(which)
    return None


def _node_exe(home: Path) -> str:
    found = resolve_node_exe(home)
    return str(found) if found is not None else "node"


def _esbuild_cmd(bridge: Path, node: Path) -> list[str] | None:
    """Build argv to run esbuild without ``npx`` / ``.cmd`` (Windows-safe)."""
    win = bridge / "node_modules" / "@esbuild" / "win32-x64" / "esbuild.exe"
    if win.is_file():
        return [str(win)]
    for plat in ("linux-x64", "linux-arm64", "darwin-x64", "darwin-arm64"):
        native = bridge / "node_modules" / "@esbuild" / plat / "esbuild"
        if native.is_file() and os.access(native, os.X_OK):
            return [str(native)]
    # JS CLI entry (works when esbuild is installed; invoke via node, never bare path).
    js_cli = bridge / "node_modules" / "esbuild" / "bin" / "esbuild"
    if js_cli.is_file() and node.is_file():
        return [str(node), str(js_cli)]
    return None


def _infra_fail(message: str, *, hint: str | None = None) -> DualJoinResult:
    raw: dict[str, Any] = {"ok": False, "fatal": message}
    if hint:
        raw["hint"] = hint
    return DualJoinResult(
        ok=False,
        roster_names=[],
        room_created=False,
        raw=raw,
        exit_code=2,
    )


def ensure_spike_bundle(
    *,
    bridge: Path,
    home: Path,
    cache_bundle: Path,
    env: dict[str, str],
) -> DualJoinResult | None:
    """
    Ensure ESM spike host bundle exists. Prefer prebuilt (portable after prune).

    Returns DualJoinResult on hard failure, else None.
    """
    prebuilt = prebuilt_spike_bundle(bridge)
    host_src = bridge / "scripts" / "selftest_audio_spike_host.mjs"

    def _cache_ok() -> bool:
        return cache_bundle.is_file() and cache_bundle.stat().st_size > 0

    # Refresh from shipped prebuilt when missing or stale (in-place zip upgrades
    # keep logs/, so an old cache must not block a newer prebuilt).
    if prebuilt.is_file() and prebuilt.stat().st_size > 0:
        need_copy = True
        if _cache_ok():
            pstat = prebuilt.stat()
            cstat = cache_bundle.stat()
            need_copy = (
                pstat.st_mtime_ns > cstat.st_mtime_ns or pstat.st_size != cstat.st_size
            )
        if need_copy:
            cache_bundle.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(prebuilt, cache_bundle)

    # Dev path: rebuild when source is newer than cache and esbuild is available.
    src_newer = (
        host_src.is_file()
        and _cache_ok()
        and host_src.stat().st_mtime_ns > cache_bundle.stat().st_mtime_ns
    )
    if _cache_ok() and not src_newer:
        return None

    if not host_src.is_file():
        if _cache_ok():
            return None
        return _infra_fail(
            f"missing selftest host source and prebuilt bundle ({prebuilt.name})",
            hint="Reinstall portable zip or run bridge npm ci + build selftest host.",
        )

    node_path = resolve_node_exe(home)
    if node_path is None or not node_path.is_file():
        if _cache_ok():
            return None
        return _infra_fail(
            "Node.js not found for selftest bundle build",
            hint=(
                "Portable zip should include runtime\\node\\node.exe. "
                "Or install Node 20+ and ensure `node` is on PATH."
            ),
        )

    esbuild = _esbuild_cmd(bridge, node_path)
    if esbuild is None:
        if _cache_ok():
            return None
        return _infra_fail(
            "esbuild missing (portable zip prunes devDependencies) and no prebuilt "
            f"{prebuilt.name}",
            hint=(
                "Use a zip that ships bridge/scripts/selftest_audio_spike_host.esm.js, "
                "or from bridge/: npm ci && node node_modules/esbuild/bin/esbuild "
                "scripts/selftest_audio_spike_host.mjs --bundle --format=esm "
                "--platform=browser --outfile=scripts/selftest_audio_spike_host.esm.js"
            ),
        )

    cmd = [
        *esbuild,
        str(host_src),
        "--bundle",
        "--format=esm",
        "--platform=browser",
        f"--outfile={cache_bundle}",
        "--log-override:direct-eval=silent",
    ]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(bridge),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError as exc:
        if _cache_ok():
            return None
        return _infra_fail(
            f"failed to launch esbuild ({cmd[0]}): {exc}",
            hint="Use portable Node under runtime\\node; do not rely on npx.cmd.",
        )
    if proc.returncode != 0 or not cache_bundle.is_file():
        if _cache_ok():
            return None
        err = (proc.stderr or proc.stdout or "").strip()[:400]
        return _infra_fail(
            f"esbuild selftest host failed (exit {proc.returncode}): {err or 'no output'}",
            hint=f"Command: {' '.join(cmd)}",
        )
    # Keep a copy next to scripts for next portable packaging / cache miss.
    try:
        if not prebuilt.is_file() or (
            cache_bundle.stat().st_mtime_ns > prebuilt.stat().st_mtime_ns
        ):
            shutil.copy2(cache_bundle, prebuilt)
    except OSError:
        pass
    return None


def run_dual_join(
    *,
    app_home: Path | None = None,
    env: dict[str, str] | None = None,
    timeout_s: float = 180.0,
    playlist: list[dict[str, Any]] | None = None,
    audio_dir: Path | None = None,
    capture_wav: Path | None = None,
    playlist_ms: int | None = None,
) -> DualJoinResult:
    """
    Run Node dual-join harness.

    Exit codes from Node: 0 ok, 1 fail, 2 missing secrets / infra.
    Optional ``playlist`` + ``audio_dir`` publish corpus WAVs (path C) and write
    remote capture to ``capture_wav``.
    """
    home = resolve_app_home(app_home)
    load_dotenv(home / ".env")
    os.environ.setdefault("JAZZ_SCRIBE_HOME", str(home))

    bridge = bridge_root(home)
    script = dual_join_script(bridge)
    if not script.is_file():
        return _infra_fail(
            f"missing dual-join script: {script}",
            hint="Portable zip must include bridge/scripts/run_selftest_dual_join.mjs",
        )

    merged = dict(os.environ)
    if env:
        merged.update(env)

    if not (merged.get("JAZZ_SDK_KEY") or "").strip() and not (
        merged.get("JAZZ_SDK_KEY_FILE") or ""
    ).strip():
        return DualJoinResult(
            ok=False,
            roster_names=[],
            room_created=False,
            raw={
                "ok": False,
                "missing": ["JAZZ_SDK_KEY"],
                "note": "Set env / .env / Cursor Secrets; do not paste in chat.",
            },
            exit_code=2,
        )

    node_path = resolve_node_exe(home)
    if node_path is None or not node_path.is_file():
        return _infra_fail(
            "Node.js executable not found",
            hint=(
                "Expected portable runtime\\node\\node.exe next to jazz-scribe.cmd, "
                "or `node` on PATH. Re-extract the zip or install Node 20+."
            ),
        )

    browser_dir = home / "runtime" / "browser"
    browser_dir.mkdir(parents=True, exist_ok=True)
    merged["PLAYWRIGHT_BROWSERS_PATH"] = str(browser_dir)
    chromium = _find_chromium(home)
    if chromium is not None:
        merged.setdefault("PLAYWRIGHT_CHROMIUM", str(chromium))
        merged.setdefault("CHROME_PATH", str(chromium))

    # Put portable node first so child scripts never need npx.cmd on PATH.
    node_dir = str(node_path.parent)
    merged["PATH"] = node_dir + os.pathsep + merged.get("PATH", "")

    # Windows-safe bundle path (avoid hard-coded /tmp).
    cache = home / "logs" / "selftest-cache"
    cache.mkdir(parents=True, exist_ok=True)
    bundle = cache / "selftest_audio_spike_host.esm.js"
    bundle_err = ensure_spike_bundle(
        bridge=bridge, home=home, cache_bundle=bundle, env=merged
    )
    if bundle_err is not None:
        return bundle_err

    merged["SELFTEST_AUDIO_SPIKE_BUNDLE"] = str(bundle)
    merged["SELFTEST_BUNDLE_DIR"] = str(cache)

    if playlist and audio_dir is not None:
        manifest = cache / "selftest-playlist.json"
        slim = [
            {
                "id": p["id"],
                "speaker": p.get("speaker"),
                "file": Path(str(p.get("file") or p.get("path") or "")).name,
                "pause_ms_after": p.get("pause_ms_after", 0),
            }
            for p in playlist
        ]
        manifest.write_text(json.dumps(slim, ensure_ascii=False), encoding="utf-8")
        merged["SELFTEST_PLAYLIST_JSON"] = str(manifest)
        merged["SELFTEST_AUDIO_DIR"] = str(audio_dir.resolve())
        if playlist_ms is not None:
            merged["SELFTEST_PLAYLIST_MS"] = str(int(playlist_ms))
            merged["SELFTEST_CAPTURE_MS"] = str(int(playlist_ms) + 35000)
            merged["SELFTEST_PRE_PLAY_SETTLE_MS"] = "8000"
        if capture_wav is not None:
            capture_wav.parent.mkdir(parents=True, exist_ok=True)
            merged["SELFTEST_CAPTURE_WAV"] = str(capture_wav.resolve())

    try:
        proc = subprocess.run(
            [str(node_path), str(script)],
            cwd=str(bridge),
            env=merged,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
    except FileNotFoundError as exc:
        return _infra_fail(
            f"failed to launch dual-join ({node_path}): {exc}",
            hint="Check runtime\\node\\node.exe exists and is not blocked by antivirus.",
        )
    except OSError as exc:
        return _infra_fail(
            f"OS error launching dual-join: {exc}",
            hint="Check Node binary architecture (win-x64) matches this machine.",
        )

    raw = scrub_secrets(parse_dual_join_stdout(proc.stdout or proc.stderr or ""))
    if not raw.get("ok") and proc.returncode not in (0, 1, 2):
        raw.setdefault(
            "stderr_tail",
            (proc.stderr or "")[-400:] or (proc.stdout or "")[-400:],
        )
    names = [str(x) for x in (raw.get("participants") or raw.get("roster_names") or [])]
    if not names and isinstance(raw.get("scribe"), dict):
        for p in raw["scribe"].get("participants") or []:
            if isinstance(p, dict) and p.get("name"):
                names.append(str(p["name"]))
    ok = bool(raw.get("ok")) and roster_has_disclosure(names)
    return DualJoinResult(
        ok=ok,
        roster_names=names,
        room_created=bool(
            raw.get("room_created")
            or (raw.get("speaker") or {}).get("room", {}).get("created")
        ),
        raw=raw if isinstance(raw, dict) else {"ok": False},
        exit_code=0 if ok else (2 if proc.returncode == 2 else (proc.returncode or 1)),
    )


def live_runtime_hints(home: Path | None = None) -> list[str]:
    """Messages for --self-check about live selftest dependencies."""
    h = resolve_app_home(home)
    bridge = bridge_root(h)
    hints: list[str] = []
    node = resolve_node_exe(h)
    if node is None:
        hints.append(
            "live selftest: Node missing (need runtime\\node\\node.exe or node on PATH)"
        )
    else:
        hints.append(f"live selftest: node={node}")
    script = dual_join_script(bridge)
    if not script.is_file():
        hints.append(f"live selftest: missing {script}")
    bundle = prebuilt_spike_bundle(bridge)
    if bundle.is_file():
        hints.append(f"live selftest: prebuilt host bundle present ({bundle.name})")
    elif _esbuild_cmd(bridge, node or Path("node")) is not None:
        hints.append("live selftest: esbuild available (can build host bundle)")
    else:
        hints.append(
            "live selftest: missing selftest_audio_spike_host.esm.js "
            "(and esbuild pruned) — live selftest will fail"
        )
    pw = bridge / "node_modules" / "playwright-core" / "cli.js"
    if pw.is_file():
        hints.append("live selftest: playwright-core present")
    else:
        hints.append("live selftest: playwright-core missing under bridge/node_modules")
    return hints
