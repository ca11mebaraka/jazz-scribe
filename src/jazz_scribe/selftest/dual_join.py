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


def _node_exe(home: Path) -> str:
    for cand in (
        home / "runtime" / "node" / "node.exe",
        home / "runtime" / "node" / "node",
    ):
        if cand.is_file():
            return str(cand)
    return shutil.which("node") or "node"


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

    Exit codes from Node: 0 ok, 1 fail, 2 missing secrets.
    Optional ``playlist`` + ``audio_dir`` publish corpus WAVs (path C) and write
    remote capture to ``capture_wav``.
    """
    home = resolve_app_home(app_home)
    load_dotenv(home / ".env")
    os.environ.setdefault("JAZZ_SCRIBE_HOME", str(home))

    bridge = bridge_root(home)
    script = dual_join_script(bridge)
    if not script.is_file():
        return DualJoinResult(
            ok=False,
            roster_names=[],
            room_created=False,
            raw={"ok": False, "fatal": f"missing script {script}"},
            exit_code=2,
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

    browser_dir = home / "runtime" / "browser"
    browser_dir.mkdir(parents=True, exist_ok=True)
    merged["PLAYWRIGHT_BROWSERS_PATH"] = str(browser_dir)
    chromium = _find_chromium(home)
    if chromium is not None:
        merged.setdefault("PLAYWRIGHT_CHROMIUM", str(chromium))
        merged.setdefault("CHROME_PATH", str(chromium))

    # Windows-safe bundle path (avoid hard-coded /tmp).
    cache = home / "logs" / "selftest-cache"
    cache.mkdir(parents=True, exist_ok=True)
    bundle = cache / "selftest_audio_spike_host.esm.js"
    # Prefer prebuilt repo artifact if present under bridge.
    prebuilt = bridge / "scripts" / "selftest_audio_spike_host.esm.js"
    if prebuilt.is_file() and not bundle.is_file():
        shutil.copy2(prebuilt, bundle)
    # Always rebuild bundle from current host sources for playlist/PCM features.
    host_src = bridge / "scripts" / "selftest_audio_spike_host.mjs"
    if host_src.is_file():
        esbuild = bridge / "node_modules" / "esbuild" / "bin" / "esbuild"
        if esbuild.is_file():
            build_cmd = [
                str(esbuild),
                str(host_src),
                "--bundle",
                "--format=esm",
                "--platform=browser",
                f"--outfile={bundle}",
                "--log-override:direct-eval=silent",
            ]
        else:
            build_cmd = [
                "npx",
                "--yes",
                "esbuild",
                str(host_src),
                "--bundle",
                "--format=esm",
                "--platform=browser",
                f"--outfile={bundle}",
                "--log-override:direct-eval=silent",
            ]
        subprocess.run(
            build_cmd,
            cwd=str(bridge),
            env=merged,
            capture_output=True,
            text=True,
            check=False,
        )
    merged["SELFTEST_AUDIO_SPIKE_BUNDLE"] = str(bundle)
    merged["SELFTEST_BUNDLE_DIR"] = str(cache)

    if playlist and audio_dir is not None:
        manifest = cache / "selftest-playlist.json"
        # Node serves files by basename from audio_dir.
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

    node = _node_exe(home)
    proc = subprocess.run(
        [node, str(script)],
        cwd=str(bridge),
        env=merged,
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )
    raw = scrub_secrets(parse_dual_join_stdout(proc.stdout or proc.stderr or ""))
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
