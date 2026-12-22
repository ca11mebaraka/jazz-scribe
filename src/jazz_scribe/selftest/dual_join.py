"""Dual-join harness wrapper (createRoom + two contexts). Live needs JAZZ_SDK_KEY."""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jazz_scribe.dotenv_util import load_dotenv
from jazz_scribe.self_check import resolve_app_home
from jazz_scribe.selftest.roles import SCRIBE_DISPLAY_NAME, SPEAKER_DISPLAY_NAME

_RE_PSW_QUERY = re.compile(r"([?&]psw=)[^&\s\"']+", re.IGNORECASE)
_RE_BEARER = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)
_RE_JAZZ_KEY = re.compile(
    r"\b(JAZZ_SDK_KEY|TYPESAFE_API_KEY|JAZZ_ROOM_PASSWORD)\s*[:=]\s*\S+",
    re.IGNORECASE,
)

# Env override for dual-join wall clock (seconds). Also accepted: SELFTEST_DUAL_JOIN_TIMEOUT_S.
_TIMEOUT_ENV_KEYS = (
    "JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S",
    "SELFTEST_DUAL_JOIN_TIMEOUT_S",
)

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
    if isinstance(obj, str):
        return redact_secret_text(obj)
    return obj


def redact_secret_text(text: str) -> str:
    """Mask invite passwords / bearer tokens in free-form log text."""
    if not text:
        return text
    out = _RE_PSW_QUERY.sub(r"\1***", text)
    out = _RE_BEARER.sub(r"\1***", out)
    out = _RE_JAZZ_KEY.sub(r"\1=***", out)
    return out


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


def node_result_json_path(artifacts_dir: Path) -> Path:
    """Path where Node writes dual-join JSON before leave/close finishes."""
    return artifacts_dir / "dual-join-node-result.json"


def load_early_dual_join_result(artifacts_dir: Path | None) -> dict[str, Any] | None:
    """
    Load early Node result written to SELFTEST_RESULT_JSON.

    Customer v0.1.15: process hung after same_room; Python dual-join.json was
    only a timeout envelope (stdout_tail=null). If Node already flushed a
    result file, we can finish without waiting for process exit.
    """
    if artifacts_dir is None:
        return None
    path = node_result_json_path(artifacts_dir)
    if not path.is_file() or path.stat().st_size <= 0:
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return None
    if not isinstance(raw, dict):
        return None
    # Accept timeout-recoverable payloads that look like dual-join / spike JSON.
    if raw.get("fatal") and not (
        raw.get("participants") or raw.get("speaker") or raw.get("scribe")
    ):
        # Pure error object is still useful if process never exited cleanly.
        return raw
    if any(k in raw for k in ("participants", "speaker", "scribe", "spikeOk", "mode", "ok")):
        return raw
    return None


def dual_join_result_from_raw(
    raw: dict[str, Any],
    *,
    exit_code: int,
    artifacts: dict[str, str] | None = None,
    timeout_s: float | None = None,
) -> DualJoinResult:
    """Build DualJoinResult from Node JSON (stdout or early result file)."""
    data = scrub_secrets(raw if isinstance(raw, dict) else {"ok": False})
    if artifacts:
        data["artifacts"] = {**(data.get("artifacts") or {}), **artifacts}
    if timeout_s is not None:
        data["timeout_s"] = timeout_s
    names = [str(x) for x in (data.get("participants") or data.get("roster_names") or [])]
    if not names and isinstance(data.get("scribe"), dict):
        for p in data["scribe"].get("participants") or []:
            if isinstance(p, dict) and p.get("name"):
                names.append(str(p["name"]))
    ok = bool(data.get("ok")) and roster_has_disclosure(names)
    return DualJoinResult(
        ok=ok,
        roster_names=names,
        room_created=bool(
            data.get("room_created") or (data.get("speaker") or {}).get("room", {}).get("created")
        ),
        raw=data,
        exit_code=exit_code,
    )


def roster_has_disclosure(names: list[str]) -> bool:
    norm = {n.casefold() for n in names}
    return SPEAKER_DISPLAY_NAME.casefold() in norm and SCRIBE_DISPLAY_NAME.casefold() in norm


def _find_chromium(home: Path) -> Path | None:
    from jazz_scribe.live import find_chromium_markers

    hits = find_chromium_markers(home / "runtime" / "browser")
    return hits[0] if hits else None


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


def _infra_fail(
    message: str,
    *,
    hint: str | None = None,
    extra: dict[str, Any] | None = None,
) -> DualJoinResult:
    raw: dict[str, Any] = {"ok": False, "fatal": message}
    if hint:
        raw["hint"] = hint
    if extra:
        raw.update(extra)
    return DualJoinResult(
        ok=False,
        roster_names=[],
        room_created=False,
        raw=raw,
        exit_code=2,
    )


def resolve_dual_join_timeout_s(
    requested: float | None = None,
    *,
    env: dict[str, str] | None = None,
) -> float:
    """
    Resolve dual-join wall timeout.

    Precedence: explicit ``requested`` if > 0, else env override, else 180s.
    Clamped to [30, 900].
    """
    env_map = env if env is not None else os.environ
    value: float | None = None
    if requested is not None and float(requested) > 0:
        value = float(requested)
    else:
        for key in _TIMEOUT_ENV_KEYS:
            raw = (env_map.get(key) or "").strip()
            if not raw:
                continue
            try:
                value = float(raw)
                break
            except ValueError:
                continue
    if value is None:
        value = 180.0
    return float(min(900.0, max(30.0, value)))


def _tail_text(text: str, *, max_chars: int = 1200) -> str:
    text = redact_secret_text(text or "")
    if len(text) <= max_chars:
        return text
    return text[-max_chars:]


def kill_process_tree(pid: int) -> None:
    """Best-effort kill of pid and descendants (Chromium children on Windows)."""
    if pid <= 0:
        return
    if sys.platform == "win32":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True,
                text=True,
                check=False,
                timeout=15,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
        return
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            os.kill(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            pass


def _write_artifact(path: Path, body: str) -> str | None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body or "", encoding="utf-8", errors="replace")
        return str(path)
    except OSError:
        return None


def decode_subprocess_bytes(data: bytes) -> str:
    """Decode child output; never raise on Windows cp1251 / Chromium noise."""
    if not data:
        return ""
    # Prefer UTF-8; replace invalid (e.g. 0x93 from cp1251/OEM) so the reader
    # thread never dies and pipes keep draining.
    return data.decode("utf-8", errors="replace")


def _drain_pipe(
    pipe: Any,
    chunks: list[str],
    *,
    echo: bool,
    prefix: str,
) -> None:
    """Read binary pipe forever until EOF; decode with replace (never abort)."""
    try:
        while True:
            try:
                block = pipe.read(4096)
            except (ValueError, OSError) as exc:
                chunks.append(f"\n[dual-join-reader-io] {exc}\n")
                break
            if not block:
                break
            try:
                text = decode_subprocess_bytes(block)
            except Exception as exc:  # noqa: BLE001 — reader must not die
                text = f"\n[dual-join-reader-decode] {exc}\n"
            chunks.append(text)
            if echo:
                try:
                    sys.stderr.buffer.write(f"{prefix}{text}".encode("utf-8", errors="replace"))
                    sys.stderr.buffer.flush()
                except Exception:
                    try:
                        sys.stderr.write(f"{prefix}{text}")
                        sys.stderr.flush()
                    except Exception:
                        pass
    except Exception as exc:  # noqa: BLE001
        chunks.append(f"\n[dual-join-reader-fatal] {exc}\n")
    finally:
        try:
            pipe.close()
        except OSError:
            pass


def run_node_dual_join_process(
    *,
    cmd: list[str],
    cwd: Path,
    env: dict[str, str],
    timeout_s: float,
    artifacts_dir: Path | None,
) -> tuple[int, str, str, bool]:
    """
    Run Node dual-join with live stderr echo, timeout, and process-tree kill.

    Returns ``(returncode, stdout, stderr, timed_out)``.
    On timeout returncode is -9 and timed_out is True.

    Pipes are binary; decoding uses ``errors='replace'`` so a Windows
    cp1251/Chromium byte (e.g. 0x93) cannot kill the reader thread and stall
    the child on a full pipe.
    """
    child_env = dict(env)
    # Nudge Node/Python children toward UTF-8 on Windows consoles.
    child_env.setdefault("PYTHONUTF8", "1")
    child_env.setdefault("PYTHONIOENCODING", "utf-8")

    popen_kwargs: dict[str, Any] = {
        "cwd": str(cwd),
        "env": child_env,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": False,  # binary — decode ourselves
        "bufsize": 0,
    }
    if sys.platform != "win32":
        # Separate session so SIGKILL of the group reaps Chromium children.
        popen_kwargs["start_new_session"] = True
    # On Windows do not CREATE_NEW_PROCESS_GROUP: it isolates the tree from
    # console Ctrl+C. taskkill /T still reaps children by root PID.

    proc = subprocess.Popen(cmd, **popen_kwargs)
    out_chunks: list[str] = []
    err_chunks: list[str] = []
    t_out = threading.Thread(
        target=_drain_pipe,
        args=(proc.stdout, out_chunks),
        kwargs={"echo": False, "prefix": ""},
        daemon=True,
        name="dual-join-stdout",
    )
    t_err = threading.Thread(
        target=_drain_pipe,
        args=(proc.stderr, err_chunks),
        kwargs={"echo": True, "prefix": "[dual-join] "},
        daemon=True,
        name="dual-join-stderr",
    )
    t_out.start()
    t_err.start()

    timed_out = False

    def _reap_after_kill() -> None:
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
            except OSError:
                pass
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass

    try:
        try:
            proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            kill_process_tree(proc.pid)
            _reap_after_kill()
        except KeyboardInterrupt:
            kill_process_tree(proc.pid)
            _reap_after_kill()
            raise
    finally:
        if proc.poll() is None:
            kill_process_tree(proc.pid)
            _reap_after_kill()

    t_out.join(timeout=2)
    t_err.join(timeout=2)
    stdout = "".join(out_chunks)
    stderr = "".join(err_chunks)

    if artifacts_dir is not None:
        _write_artifact(artifacts_dir / "dual-join-stdout.txt", stdout)
        _write_artifact(artifacts_dir / "dual-join-stderr.txt", stderr)
        if timed_out:
            meta = {
                "timed_out": True,
                "timeout_s": timeout_s,
                "cmd": cmd,
                "cwd": str(cwd),
                "pid": proc.pid,
            }
            _write_artifact(
                artifacts_dir / "dual-join-timeout.json",
                json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
            )

    code = -9 if timed_out else int(proc.returncode if proc.returncode is not None else 1)
    return code, stdout, stderr, timed_out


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
            need_copy = pstat.st_mtime_ns > cstat.st_mtime_ns or pstat.st_size != cstat.st_size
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
        node_hint = (
            r"Portable zip should include runtime\node\node.exe. "
            if sys.platform == "win32"
            else "Expected runtime/node/node (or Node 20+ on PATH). "
        )
        return _infra_fail(
            "Node.js not found for selftest bundle build",
            hint=node_hint + "Or install Node 20+ and ensure `node` is on PATH.",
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
        esbuild_hint = (
            r"Use portable Node under runtime\node; do not rely on npx.cmd."
            if sys.platform == "win32"
            else "Use portable Node under runtime/node (avoid npx wrappers)."
        )
        return _infra_fail(
            f"failed to launch esbuild ({cmd[0]}): {exc}",
            hint=esbuild_hint,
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
    timeout_s: float | None = None,
    playlist: list[dict[str, Any]] | None = None,
    audio_dir: Path | None = None,
    capture_wav: Path | None = None,
    playlist_ms: int | None = None,
    artifacts_dir: Path | None = None,
) -> DualJoinResult:
    """
    Run Node dual-join harness.

    Exit codes from Node: 0 ok, 1 fail, 2 missing secrets / infra / timeout.
    Optional ``playlist`` + ``audio_dir`` publish corpus WAVs (path C) and write
    remote capture to ``capture_wav``.
    """
    home = resolve_app_home(app_home)
    load_dotenv(home / ".env")

    bridge = bridge_root(home)
    script = dual_join_script(bridge)
    if not script.is_file():
        return _infra_fail(
            f"missing dual-join script: {script}",
            hint="Portable zip must include bridge/scripts/run_selftest_dual_join.mjs",
        )

    # Prefer child env only — do not leak JAZZ_SCRIBE_HOME into the parent process
    # (pytest-randomly + doctor/--self-check would otherwise see a stale tmp home).
    merged = dict(os.environ)
    merged.setdefault("JAZZ_SCRIBE_HOME", str(home))
    if env:
        merged.update(env)

    effective_timeout = resolve_dual_join_timeout_s(timeout_s, env=merged)

    if (
        not (merged.get("JAZZ_SDK_KEY") or "").strip()
        and not (merged.get("JAZZ_SDK_KEY_FILE") or "").strip()
    ):
        return DualJoinResult(
            ok=False,
            roster_names=[],
            room_created=False,
            raw={
                "ok": False,
                "missing": ["JAZZ_SDK_KEY"],
                "note": (
                    "Задайте JAZZ_SDK_KEY в .env / окружении / Cursor Secrets; "
                    "не вставляйте ключ в чат. Проверка: jazz-scribe doctor."
                ),
                "hint": (
                    (
                        "Скопируйте .env.example → .env рядом с jazz-scribe.cmd и "
                        if sys.platform == "win32"
                        else "Скопируйте .env.example → .env в каталоге приложения и "
                    )
                    + "заполните JAZZ_SDK_KEY (значение не логируется). "
                    "Без ключа live selftest не запускает Chromium."
                ),
            },
            exit_code=2,
        )

    node_path = resolve_node_exe(home)
    if node_path is None or not node_path.is_file():
        if sys.platform == "win32":
            node_missing = (
                r"Expected portable runtime\node\node.exe next to jazz-scribe.cmd, "
                "or `node` on PATH. Re-extract the zip or install Node 20+."
            )
        else:
            node_missing = (
                "Expected portable runtime/node/node, or `node` on PATH. "
                "Re-extract the zip or install Node 20+."
            )
        return _infra_fail(
            "Node.js executable not found",
            hint=node_missing,
        )

    browser_dir = home / "runtime" / "browser"
    browser_dir.mkdir(parents=True, exist_ok=True)
    merged["PLAYWRIGHT_BROWSERS_PATH"] = str(browser_dir)
    chromium = _find_chromium(home)
    if chromium is not None:
        # Always pass an absolute Chromium path — Playwright does not read
        # PLAYWRIGHT_CHROMIUM by itself; the Node harness must set executablePath.
        merged["PLAYWRIGHT_CHROMIUM"] = str(chromium)
        merged["CHROME_PATH"] = str(chromium)
    elif not (
        (merged.get("PLAYWRIGHT_CHROMIUM") or "").strip()
        or (merged.get("CHROME_PATH") or "").strip()
    ):
        from jazz_scribe.errors_ru import chromium_manual_install_hint

        return _infra_fail(
            f"Chromium not found under {browser_dir}",
            hint=(
                "First live/selftest installs Chromium into runtime/browser. "
                "Re-run, or: "
                + chromium_manual_install_hint(with_system_ca=False)
            ),
        )
    else:
        chromium = Path(
            (merged.get("PLAYWRIGHT_CHROMIUM") or merged.get("CHROME_PATH") or "").strip()
        )

    # Put portable node first so child scripts never need npx.cmd on PATH.
    node_dir = str(node_path.parent)
    merged["PATH"] = node_dir + os.pathsep + merged.get("PATH", "")
    merged["SELFTEST_STAGE_LOG"] = "1"
    # Never inherit live-bridge 15m dwell into dual-join Node children.
    # Selftest uses publish/capture ms only (run_selftest_audio_spike.mjs).
    merged["JAZZ_BRIDGE_DWELL_MS"] = merged.get("SELFTEST_BRIDGE_DWELL_MS") or "1"
    merged["JAZZ_SELFTEST_MODE"] = "dual-join"

    # Windows-safe bundle path (avoid hard-coded /tmp).
    cache = home / "logs" / "selftest-cache"
    cache.mkdir(parents=True, exist_ok=True)
    bundle = cache / "selftest_audio_spike_host.esm.js"
    bundle_err = ensure_spike_bundle(bridge=bridge, home=home, cache_bundle=bundle, env=merged)
    if bundle_err is not None:
        return bundle_err

    merged["SELFTEST_AUDIO_SPIKE_BUNDLE"] = str(bundle)
    merged["SELFTEST_BUNDLE_DIR"] = str(cache)

    art = artifacts_dir
    if art is None and capture_wav is not None:
        art = capture_wav.parent
    if art is None:
        art = home / "logs" / "selftest-dual-join"
    art.mkdir(parents=True, exist_ok=True)
    # Node writes dual-join JSON here before leave/close; on timeout Python
    # prefers this file over a pure infra-timeout envelope (v0.1.15 hang).
    # Must be absolute: Node children run with cwd=bridge/, so a relative
    # meetings/... path would resolve to bridge/meetings/... (ENOENT on Win).
    result_json = node_result_json_path(art).resolve()
    result_json.parent.mkdir(parents=True, exist_ok=True)
    merged["SELFTEST_RESULT_JSON"] = str(result_json)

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

    cmd = [str(node_path), str(script)]
    print(
        f"dual-join: SELFTEST mode (not live sdk_session dwell) "
        f"script={script.name} timeout_s={effective_timeout} chromium={chromium}",
        flush=True,
    )
    try:
        code, stdout, stderr, timed_out = run_node_dual_join_process(
            cmd=cmd,
            cwd=bridge,
            env=merged,
            timeout_s=effective_timeout,
            artifacts_dir=art,
        )
    except FileNotFoundError as exc:
        if sys.platform == "win32":
            launch_hint = (
                r"Проверьте runtime\node\node.exe: файл на месте и не в карантине антивируса. "
                "Права admin не нужны."
            )
        else:
            launch_hint = (
                "Проверьте runtime/node/node (или Node в PATH): файл на месте и исполняемый. "
                "Права admin не нужны."
            )
        return _infra_fail(
            f"failed to launch dual-join ({node_path}): {exc}",
            hint=launch_hint,
        )
    except OSError as exc:
        return _infra_fail(
            f"OS error launching dual-join: {exc}",
            hint=(
                "Архитектура Node должна быть win-x64. "
                "Путь с кириллицей/пробелами допустим; проверьте права записи в logs/."
            ),
        )

    stdout_path = art / "dual-join-stdout.txt"
    stderr_path = art / "dual-join-stderr.txt"
    stderr_tail = _tail_text(stderr, max_chars=1200)
    stdout_tail = _tail_text(stdout, max_chars=800)
    art_paths = {
        "stdout": str(stdout_path),
        "stderr": str(stderr_path),
        "result_json": str(result_json),
    }

    early = load_early_dual_join_result(art)
    stdout_raw = scrub_secrets(parse_dual_join_stdout(stdout or ""))
    # Prefer a real Node payload over empty/no-JSON parse of blank stdout.
    stdout_usable = (
        isinstance(stdout_raw, dict)
        and not stdout_raw.get("fatal")
        and (
            stdout_raw.get("participants") is not None
            or stdout_raw.get("speaker") is not None
            or stdout_raw.get("scribe") is not None
            or stdout_raw.get("mode") == "dual-join"
        )
    )
    if early and not stdout_usable:
        preferred: dict[str, Any] = early
    elif stdout_usable:
        preferred = stdout_raw
    else:
        preferred = early or stdout_raw

    if timed_out:
        print(
            f"dual-join: TIMEOUT after {effective_timeout}s — killed process tree. "
            f"stderr tail:\n{stderr_tail or '(empty)'}",
            flush=True,
        )
        if stdout_tail:
            print(f"dual-join: stdout tail:\n{stdout_tail}", flush=True)
        if early is not None:
            print(
                "dual-join: recovered early Node result file after timeout "
                f"({result_json.name}); not treating as pure infra timeout.",
                flush=True,
            )
            preferred = dict(early)
            preferred["timed_out"] = True
            preferred["recovered_from_result_file"] = True
            preferred["timeout_s"] = effective_timeout
            if stderr_tail and not preferred.get("stderr_tail"):
                preferred["stderr_tail"] = stderr_tail
            recovered_code = 0 if preferred.get("ok") else 1
            return dual_join_result_from_raw(
                preferred,
                exit_code=recovered_code,
                artifacts=art_paths,
                timeout_s=effective_timeout,
            )
        return _infra_fail(
            f"dual-join timed out after {effective_timeout}s ({node_path.name} {script.name})",
            hint=(
                "Check stage logs above / dual-join-stderr.txt. Common causes: "
                "Chromium missing or blocked, network/proxy to salutejazz.ru, "
                "createRoom/join hung, or raise timeout via "
                "JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S / --timeout. "
                f"Artifacts: {art}"
            ),
            extra={
                "timed_out": True,
                "timeout_s": effective_timeout,
                "stderr_tail": stderr_tail or None,
                "stdout_tail": stdout_tail or None,
                "artifacts": art_paths,
            },
        )

    raw = preferred if isinstance(preferred, dict) else {"ok": False}
    if not raw.get("ok") and code not in (0, 1, 2):
        raw.setdefault("stderr_tail", stderr_tail or stdout_tail)
    if stderr_tail and not raw.get("stderr_tail"):
        raw["stderr_tail"] = stderr_tail
    result = dual_join_result_from_raw(
        raw,
        exit_code=code,
        artifacts=art_paths,
        timeout_s=effective_timeout,
    )
    # Normalize exit: disclosure ok → 0; missing secrets stay 2.
    if result.ok:
        return DualJoinResult(
            ok=True,
            roster_names=result.roster_names,
            room_created=result.room_created,
            raw=result.raw,
            exit_code=0,
        )
    exit_code = 2 if code == 2 else (code if code > 0 else 1)
    return DualJoinResult(
        ok=False,
        roster_names=result.roster_names,
        room_created=result.room_created,
        raw=result.raw,
        exit_code=exit_code,
    )


def live_runtime_hints(home: Path | None = None) -> list[str]:
    """Messages for --self-check about live selftest dependencies."""
    h = resolve_app_home(home)
    bridge = bridge_root(h)
    hints: list[str] = []
    node = resolve_node_exe(h)
    if node is None:
        need = (
            r"runtime\node\node.exe or node on PATH"
            if sys.platform == "win32"
            else "runtime/node/node or node on PATH"
        )
        hints.append(f"live selftest: Node missing (need {need})")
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
