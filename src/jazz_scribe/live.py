"""One-shot live session: ingest + SaluteJazz bridge (portable Windows)."""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr_deps import NATIVE_IMPORT_ERRORS, describe_import_failure
from jazz_scribe.dotenv_util import load_dotenv
from jazz_scribe.ingest_server import serve_ingest
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.self_check import resolve_app_home

# Playwright layout names: Windows chrome.exe; Linux chrome; macOS Chromium binary.
_CHROMIUM_MARKERS = (
    "chrome.exe",
    "chrome",
    "chromium",
    "chromium.exe",
    "Chromium",
)


def _portable_node_candidates(home: Path) -> tuple[Path, ...]:
    """Portable Node paths: platform primary first, then shared alternates."""
    if sys.platform == "win32":
        primary = home / "runtime" / "node" / "node.exe"
        alts = (
            home / "runtime" / "node" / "node",
            home / "runtime" / "node" / "bin" / "node",
        )
    else:
        primary = home / "runtime" / "node" / "node"
        alts = (
            home / "runtime" / "node" / "bin" / "node",
            home / "runtime" / "node" / "node.exe",
        )
    return (primary, *alts)


def _chromium_install_commands() -> str:
    """Operator-facing install lines (POSIX vs cmd.exe)."""
    if sys.platform == "win32":
        return (
            "  set PLAYWRIGHT_BROWSERS_PATH=%CD%\\runtime\\browser\n"
            "  runtime\\node\\node.exe "
            "bridge\\node_modules\\playwright-core\\cli.js install chromium"
        )
    return (
        "  PLAYWRIGHT_BROWSERS_PATH=\"$PWD/runtime/browser\" \\\n"
        "  runtime/node/node "
        "bridge/node_modules/playwright-core/cli.js install chromium"
    )


def find_chromium_markers(browser_dir: Path) -> list[Path]:
    """Return Chromium binary candidates under a Playwright browsers dir."""
    if not browser_dir.is_dir():
        return []
    found: list[Path] = []
    for name in _CHROMIUM_MARKERS:
        found.extend(browser_dir.rglob(name))
    return found


@dataclass(slots=True)
class LivePaths:
    home: Path
    bridge: Path
    meetings_root: Path
    logs_dir: Path
    env_file: Path
    browser_dir: Path
    node_exe: Path
    bundle: Path


def meeting_folder_has_history(folder: Path) -> bool:
    """True when the folder already holds a meeting, not a just-created shell.

    ``MeetingStore`` creates an empty ``transcript.md`` on every start, so a
    file that merely exists is not a resumed session.
    """
    folder = Path(folder)
    if not folder.is_dir():
        return False
    transcript = folder / "transcript.md"
    try:
        if transcript.is_file() and transcript.read_text(encoding="utf-8").strip():
            return True
    except (OSError, UnicodeError):
        return True
    for name in ("events.jsonl", "transcript.jsonl", "chat.jsonl"):
        path = folder / name
        try:
            if path.is_file() and path.stat().st_size > 0:
                return True
        except OSError:
            return True
    participants = folder / "participants.json"
    if not participants.is_file():
        return False
    try:
        raw = participants.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return True
    try:
        rows = json.loads(raw)
    except ValueError:
        return True
    if isinstance(rows, list):
        return len(rows) > 0
    return True


def resume_notice(session_id: str, meetings_root: Path) -> str | None:
    """Operator line when this live start continues an existing folder."""
    if not meeting_folder_has_history(Path(meetings_root) / session_id):
        return None
    from jazz_scribe.errors_ru import meeting_resumed

    return meeting_resumed(session_id).format()


def format_live_asr_line(engine: str, profile: str) -> str:
    """Console line for live ingest banner (RU hint for record-only)."""
    line = f"  asr={engine} profile={profile}"
    if str(engine).lower() in {"none", "record", "record_only"}:
        line += " (только запись WAV, без распознавания)"
    return line


def resolve_live_paths(app_home: Path | None = None) -> LivePaths:
    home = resolve_app_home(app_home)
    node = _portable_node_candidates(home)[0]
    if not node.is_file():
        for cand in _portable_node_candidates(home)[1:]:
            if cand.is_file():
                node = cand
                break
        else:
            which = shutil.which("node")
            node = Path(which) if which else node
    return LivePaths(
        home=home,
        bridge=home / "bridge",
        meetings_root=home / "meetings",
        logs_dir=home / "logs",
        env_file=home / ".env",
        browser_dir=home / "runtime" / "browser",
        node_exe=node,
        bundle=home / "bridge" / "browser" / "join_host.bundle.js",
    )


def _env_present(name: str) -> bool:
    return bool(os.environ.get(name, "").strip())


def check_live_secrets(*, mock: bool) -> list[str]:
    """Return missing required env names (never values)."""
    if mock:
        return []
    missing: list[str] = []
    if not _env_present("JAZZ_SDK_KEY") and not _env_present("JAZZ_SDK_KEY_FILE"):
        missing.append("JAZZ_SDK_KEY")
    has_room = (
        _env_present("JAZZ_ROOM_ID")
        or _env_present("JAZZ_CONFERENCE_ID")
        or _env_present("JAZZ_ROOM_URL")
    )
    if not has_room:
        missing.append("JAZZ_ROOM_ID|JAZZ_ROOM_URL")
    if not _env_present("JAZZ_ROOM_URL") and not _env_present("JAZZ_ROOM_PASSWORD"):
        # password may be embedded in URL as ?psw=
        missing.append("JAZZ_ROOM_PASSWORD (or JAZZ_ROOM_URL with ?psw=)")
    return missing


def ensure_browser_bundle(paths: LivePaths) -> None:
    if paths.bundle.is_file():
        return
    npm_cli = paths.home / "runtime" / "node" / "node_modules" / "npm" / "bin" / "npm-cli.js"
    if not paths.node_exe.is_file():
        raise RuntimeError(f"Node not found at {paths.node_exe}")
    # Prefer local esbuild script via npm if available.
    cmd = [str(paths.node_exe)]
    if npm_cli.is_file():
        cmd.extend([str(npm_cli), "run", "build:browser"])
    else:
        raise RuntimeError(
            f"Missing {paths.bundle}. Re-package with browser bundle "
            "or run: cd bridge && npm run build:browser"
        )
    proc = subprocess.run(cmd, cwd=str(paths.bridge), check=False)
    if proc.returncode != 0 or not paths.bundle.is_file():
        raise RuntimeError(
            "Failed to build bridge/browser/join_host.bundle.js. "
            "Install esbuild in bridge and run npm run build:browser."
        )


def ensure_chromium(paths: LivePaths, *, trust_system_ca: bool = False) -> None:
    paths.browser_dir.mkdir(parents=True, exist_ok=True)
    if find_chromium_markers(paths.browser_dir):
        return
    cli = paths.bridge / "node_modules" / "playwright-core" / "cli.js"
    if not cli.is_file() or not paths.node_exe.is_file():
        from jazz_scribe.errors_ru import chromium_blocked

        raise RuntimeError(
            chromium_blocked(
                RuntimeError("Playwright Chromium not found under runtime/browser")
            ).format()
            + "\nFrom the app folder run:\n"
            + _chromium_install_commands()
        )
    env = os.environ.copy()
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(paths.browser_dir)
    # Behind a TLS-inspecting proxy or a DLP agent the chain ends in an internal
    # root that Node's bundled CA list does not know, so the download fails with
    # SELF_SIGNED_CERT_IN_CHAIN. Chromium itself validates with the OS trust
    # store when NODE_USE_SYSTEM_CA=1; make the downloader agree.
    # NODE_USE_SYSTEM_CA needs Node >= 22.19; older builds ignore it silently.
    # Off by default: the system store is broad, so only opt in when the
    # operator hit a corporate root (--trust-system-ca or NODE_USE_SYSTEM_CA=1).
    if trust_system_ca:
        env["NODE_USE_SYSTEM_CA"] = "1"
    print(
        f"Устанавливаю Playwright Chromium в {paths.browser_dir} (первый live)…",
        flush=True,
    )
    proc = subprocess.run(
        [str(paths.node_exe), str(cli), "install", "chromium"],
        cwd=str(paths.bridge),
        env=env,
        check=False,
    )
    if proc.returncode != 0:
        browser_hint = (
            r"runtime\browser"
            if sys.platform == "win32"
            else "runtime/browser"
        )
        raise RuntimeError(
            "Установка Chromium не удалась (сеть / диск). "
            f"Проверьте сообщение выше; каталог {browser_hint} должен быть доступен для записи."
        )


def _probe_live_writable(paths: LivePaths) -> int | None:
    """Ensure meetings/logs dirs are writable and have free disk. None = ok."""
    from jazz_scribe.disk_util import ensure_disk_space
    from jazz_scribe.errors_ru import disk_low, path_not_writable

    for probe in (paths.meetings_root, paths.logs_dir):
        low = ensure_disk_space(probe, min_free_mb=512.0)
        if low is not None:
            err = disk_low(free_mb=low.free_mb, path=str(probe))
            print(err.format(), flush=True)
        try:
            marker = probe / ".write_probe"
            marker.write_text("ok", encoding="utf-8")
            marker.unlink(missing_ok=True)
        except OSError as exc:
            err = path_not_writable(str(probe), exc)
            print(err.format(), flush=True)
            return 2
    return None


def _load_live_env(paths: LivePaths) -> None:
    loaded = load_dotenv(paths.env_file)
    from jazz_scribe.asr.whisper_store import apply_hf_token_alias

    apply_hf_token_alias()
    if loaded:
        print(
            f"Загружены ключи .env: {', '.join(loaded)} (значения скрыты)",
            flush=True,
        )
    elif not paths.env_file.is_file():
        if sys.platform == "win32":
            env_hint = (
                "Для portable: скопируйте .env.example → .env рядом с jazz-scribe.cmd."
            )
        else:
            env_hint = (
                "Скопируйте .env.example → .env в каталоге приложения "
                "(или задайте JAZZ_SDK_KEY / JAZZ_ROOM_* в окружении)."
            )
        print(
            f"Нет файла {paths.env_file} — беру переменные процесса. {env_hint}",
            flush=True,
        )
    os.environ.setdefault("JAZZ_SCRIBE_HOME", str(paths.home))


def _ensure_live_asr_deps(asr_config: AsrConfig, home: Path) -> int | None:
    """Fail fast on ASR deps. Returns exit code on hard failure, else None."""
    if asr_config.engine not in {"faster_whisper", "auto", "gigaam"}:
        return None
    from jazz_scribe.asr_deps import (
        NATIVE_IMPORT_ERRORS,
        describe_import_failure,
        ensure_faster_whisper,
        looks_like_portable_home,
    )

    lang = (asr_config.language or "ru").lower()
    want_gigaam = asr_config.engine == "gigaam" or (
        asr_config.engine == "auto" and (lang == "ru" or lang.startswith("ru"))
    )
    if want_gigaam:
        try:
            from jazz_scribe.asr_deps import install_asr_vendor_warning_filters

            install_asr_vendor_warning_filters()
            import gigaam  # type: ignore  # noqa: F401

            print("ASR dependency OK: gigaam (RU primary)", flush=True)
        except NATIVE_IMPORT_ERRORS as exc:
            # OSError means the package is present but a native dependency of it
            # (VC++ runtime for torchaudio) is missing. That is still "gigaam is
            # unusable", so it must fall back or fail with the same clear message
            # instead of escaping as an unexpected CLI error.
            detail = describe_import_failure(exc, home)
            if asr_config.engine == "gigaam":
                print(
                    "ASR dependency error: gigaam is installed but cannot be "
                    f"imported.\n{detail}",
                    flush=True,
                )
                return 2
            print(
                "ASR note: gigaam unusable — auto falls back to faster-whisper. "
                f"Cause: {detail}",
                flush=True,
            )
            want_gigaam = False

    if asr_config.engine == "faster_whisper" or (
        asr_config.engine == "auto" and not want_gigaam
    ):
        try:
            ver = ensure_faster_whisper(
                auto_install=looks_like_portable_home(home),
            )
            print(f"ASR dependency OK: faster-whisper {ver}", flush=True)
        except Exception as exc:  # noqa: BLE001 — surface install/import errors
            print(f"ASR dependency error:\n{exc}", flush=True)
            return 2
    elif asr_config.engine == "auto" and want_gigaam:
        try:
            ensure_faster_whisper(
                auto_install=looks_like_portable_home(home),
            )
        except Exception as exc:  # noqa: BLE001 — Whisper optional when GigaAM present
            print(
                f"ASR note: faster-whisper unavailable as GigaAM fallback ({exc})",
                flush=True,
            )
    return None


def _resolve_live_polish(asr_config: AsrConfig, store, polish):  # noqa: ANN001,ANN201
    """Build or merge polish options with on-disk participants roster."""
    from dataclasses import replace

    from jazz_scribe.asr.glossary_names import load_participants_file, participants_to_pack
    from jazz_scribe.asr.glossary_packs import merge_packs, pack_to_exact_map
    from jazz_scribe.asr.polish import PolishOptions, default_polish_options

    gloss_path = (
        Path(asr_config.polish_glossary_path) if asr_config.polish_glossary_path else None
    )
    if polish is None:
        participants_pack = None
        if store.participants_path.exists():
            try:
                people = load_participants_file(store.participants_path)
                if people:
                    participants_pack = participants_to_pack(people)
            except (OSError, UnicodeError, ValueError, TypeError) as exc:
                print(f"participants glossary skipped: {exc}", flush=True)
                participants_pack = None
        base = default_polish_options(
            enabled=bool(asr_config.polish),
            glossary_path=gloss_path,
            fuzzy=False,
            meeting_dir=store.path,
            participants_pack=participants_pack,
        )
        return PolishOptions(
            enabled=base.enabled,
            numbers=bool(asr_config.polish_numbers),
            glossary=bool(asr_config.polish_glossary),
            term_map=base.term_map,
            fuzzy=base.fuzzy,
            glossary_pack=base.glossary_pack,
        )
    if store.participants_path.exists():
        try:
            people = load_participants_file(store.participants_path)
            if people:
                pack = participants_to_pack(people)
                term_map = dict(polish.term_map or {})
                term_map.update(pack_to_exact_map(pack))
                gloss_pack = (
                    merge_packs([polish.glossary_pack, pack])
                    if polish.glossary_pack is not None
                    else pack
                )
                polish = replace(
                    polish,
                    term_map=term_map,
                    glossary_pack=gloss_pack,
                    glossary=True,
                )
        except (OSError, UnicodeError, ValueError, TypeError) as exc:
            print(f"participants glossary merge skipped: {exc}", flush=True)
    return polish


def _resolve_node_exe(paths: LivePaths) -> Path | None:
    node_path = paths.node_exe
    if not node_path.is_file():
        found = shutil.which(str(node_path)) or shutil.which("node")
        if found:
            node_path = Path(found)
    return node_path if node_path.is_file() else None


def _bridge_env(
    paths: LivePaths,
    pipeline,  # noqa: ANN001
    *,
    trust_system_ca: bool = False,
    chromium_low_memory: bool = False,
) -> dict[str, str]:
    env = os.environ.copy()
    if trust_system_ca:
        env["NODE_USE_SYSTEM_CA"] = "1"
    env["JAZZ_SCRIBE_HOME"] = str(paths.home)
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(paths.browser_dir)
    node_dir = str(paths.home / "runtime" / "node")
    env["PATH"] = node_dir + os.pathsep + env.get("PATH", "")
    from jazz_scribe.display_name import format_mode_display_name

    env["JAZZ_BOT_NAME"] = format_mode_display_name(
        pipeline.bot_base_name,
        "recording",
        enabled=pipeline.mode_in_name,
    )
    if chromium_low_memory:
        env["JAZZ_CHROMIUM_LOW_MEMORY"] = "1"
    return env


def _install_stop_signals(stop_flag: threading.Event):
    """Install graceful stop on SIGINT/SIGTERM and Windows Ctrl+Break (SIGBREAK)."""

    def _request_stop(signum: int, _frame) -> None:  # noqa: ANN001
        try:
            name = signal.Signals(signum).name
        except (ValueError, AttributeError):
            name = f"SIGNAL({signum})" if signum else "SIGNAL"
        print(f"\n{name} — корректное завершение live-сессии...", flush=True)
        stop_flag.set()

    prev_int = signal.getsignal(signal.SIGINT)
    prev_term = None
    prev_break = None
    signal.signal(signal.SIGINT, _request_stop)
    if hasattr(signal, "SIGTERM"):
        prev_term = signal.getsignal(signal.SIGTERM)
        try:
            signal.signal(signal.SIGTERM, _request_stop)
        except (ValueError, OSError):
            prev_term = None
    # Windows Ctrl+Break → SIGBREAK. Closing the console is CTRL_CLOSE_EVENT:
    # Python's signal handler does not run for it (see console_stop).
    if hasattr(signal, "SIGBREAK"):
        try:
            prev_break = signal.getsignal(signal.SIGBREAK)
            signal.signal(signal.SIGBREAK, _request_stop)
        except (ValueError, OSError):
            prev_break = None
    return prev_int, prev_term, prev_break


def _finish_unless_console_closed(pipeline, console_closed: threading.Event) -> None:
    """Skip the 600s ASR drain when the console-close handler already saved audio."""
    if console_closed.is_set():
        return
    pipeline.finish()


def _restore_stop_signals(prev_int, prev_term=None, prev_break=None) -> None:  # noqa: ANN001
    try:
        signal.signal(signal.SIGINT, prev_int)
    except (ValueError, OSError):
        pass
    if prev_term is not None and hasattr(signal, "SIGTERM"):
        try:
            signal.signal(signal.SIGTERM, prev_term)
        except (ValueError, OSError):
            pass
    if prev_break is not None and hasattr(signal, "SIGBREAK"):
        try:
            signal.signal(signal.SIGBREAK, prev_break)
        except (ValueError, OSError):
            pass


def _wait_bridge(
    bridge: subprocess.Popen,
    stop_flag: threading.Event,
) -> tuple[int, bool]:
    from jazz_scribe.errors_ru import bridge_crashed_mid_meeting

    exit_code = 0
    bridge_died = False
    try:
        while not stop_flag.is_set():
            code = bridge.poll()
            if code is not None:
                print(f"Bridge exited with code {code}", flush=True)
                if int(code) != 0:
                    bridge_died = True
                    print(bridge_crashed_mid_meeting(code=int(code)).format(), flush=True)
                exit_code = code
                break
            time.sleep(0.4)
        else:
            exit_code = 0
    except KeyboardInterrupt:
        print("\nCtrl+C — корректное завершение live-сессии...", flush=True)
        exit_code = 0
    return int(exit_code or 0), bridge_died


def _shutdown_bridge(bridge: subprocess.Popen, log_fh) -> None:  # noqa: ANN001
    from jazz_scribe.errors_ru import shutdown_incomplete

    if bridge.poll() is None:
        bridge.terminate()
        try:
            bridge.wait(timeout=8)
        except subprocess.TimeoutExpired:
            bridge.kill()
            print(
                shutdown_incomplete("bridge не завершился за 8 с, процесс убит").format(),
                flush=True,
            )
    log_fh.close()


def _restore_latest_after_failed_bind(
    meetings_root: Path,
    *,
    previous: str | None,
    attempted: str,
) -> None:
    """Do not leave LATEST on a session that never started listening."""
    from jazz_scribe.session_id import read_latest_pointer, write_latest_pointer

    if read_latest_pointer(meetings_root) != attempted:
        return
    if previous == attempted:
        return
    if previous:
        write_latest_pointer(meetings_root, previous)
        return
    pointer = meetings_root / "LATEST"
    if pointer.is_file():
        pointer.unlink()


def _prepare_live_session(
    *,
    asr_config: AsrConfig,
    meeting_id: str | None,
    host: str,
    port: int,
    window_seconds: float,
    paths: LivePaths,
    mock: bool,
    polish,
    max_queued_audio_seconds: float = 300.0,
):
    from jazz_scribe import __version__
    from jazz_scribe.meeting_store import MeetingStore
    from jazz_scribe.scribe_commands import LOG_ANY_WARNING, ChatCommandsConfig
    from jazz_scribe.session_id import (
        read_latest_pointer,
        resolve_meeting_id,
        write_latest_pointer,
    )

    try:
        asr = build_asr_engine(asr_config)
    except NATIVE_IMPORT_ERRORS as exc:
        print(
            f"ASR engine import failed:\n{describe_import_failure(exc)}",
            flush=True,
        )
        return 2

    from jazz_scribe.win_path import ArtifactPathError

    session_id = resolve_meeting_id(meeting_id, meetings_root=paths.meetings_root)
    previous_latest = read_latest_pointer(paths.meetings_root)
    try:
        store = MeetingStore(paths.meetings_root, session_id)
    except ArtifactPathError as exc:
        from jazz_scribe.errors_ru import emit_cli_error

        emit_cli_error(exc.ru)
        return 2
    write_latest_pointer(paths.meetings_root, session_id)
    chat_commands = ChatCommandsConfig.resolve()
    if chat_commands.allow == "any":
        print(LOG_ANY_WARNING, flush=True)
    polish = _resolve_live_polish(asr_config, store, polish)
    pipeline = MeetingPipeline(
        store,
        asr,
        window_seconds=window_seconds,
        asr_profile=asr_config.profile,
        segment_mode="vad",
        async_asr=True,
        chat_source="mock" if mock else "sdk",
        chat_commands=chat_commands,
        polish=polish,
        max_queued_audio_seconds=max_queued_audio_seconds,
    )
    store.write_meta(
        {
            "source": "live",
            "app_version": __version__,
            "asr": asr_config.engine,
            "asr_profile": asr_config.profile,
            "asr_model": getattr(asr, "model", None),
            "asr_low_memory": bool(getattr(asr_config, "low_memory", False)),
            "window_seconds": float(window_seconds),
            "max_queued_audio_seconds": float(max_queued_audio_seconds),
            "gigaam_chunk_s": getattr(asr_config, "gigaam_chunk_s", None),
            "gigaam_chunk_overlap_s": getattr(asr_config, "gigaam_chunk_overlap_s", None),
            "gigaam_chunk_pause_snap_s": getattr(
                asr_config, "gigaam_chunk_pause_snap_s", None
            ),
            "mock_bridge": mock,
            "meeting_id": session_id,
            "segment_mode": "vad",
            "cpu_threads": getattr(asr, "cpu_threads", None),
            "recording_state": pipeline.recording_state,
        }
    )
    try:
        server, _thread = serve_ingest(pipeline.handle_line, host=host, port=port)
    except OSError as exc:
        from jazz_scribe.errors_ru import emit_cli_error, is_addr_in_use, port_in_use

        if not is_addr_in_use(exc):
            raise
        pipeline.finish()
        _restore_latest_after_failed_bind(
            paths.meetings_root,
            previous=previous_latest,
            attempted=session_id,
        )
        emit_cli_error(port_in_use(port, exc))
        return 2
    pipeline.set_control_sender(server.send_line)
    asr_line = format_live_asr_line(asr_config.engine, asr_config.profile)
    print(
        f"Ingest listening on {host}:{port}\n"
        f"  meeting -> {store.path}\n"
        f"  latest pointer -> {paths.meetings_root / 'LATEST'}\n"
        f"  logs dir -> {paths.logs_dir}\n"
        f"{asr_line}\n"
        f"  Stop with Ctrl+C (writes protocol.md)",
        flush=True,
    )
    return session_id, store, pipeline, server


def _run_bridge_session(
    *,
    paths: LivePaths,
    session_id: str,
    store,
    pipeline,
    server,
    host: str,
    port: int,
    mock: bool,
    headed: bool,
    protocol_provider: str,
    write_protocol_fn,
    trust_system_ca: bool = False,
    chromium_low_memory: bool = False,
) -> int:
    from jazz_scribe.console_stop import emergency_flush, install_windows_console_close
    from jazz_scribe.disk_util import open_rotating_log
    from jazz_scribe.errors_ru import chromium_blocked, disk_full

    node_path = _resolve_node_exe(paths)
    if node_path is None:
        server.shutdown()
        print(f"Node executable missing: {paths.node_exe}", flush=True)
        return 2

    bridge_cmd = [str(node_path), "src/index.mjs", "--host", host, "--port", str(port)]
    if mock:
        bridge_cmd.append("--mock")
    if headed:
        bridge_cmd.append("--headed")

    env = _bridge_env(
        paths,
        pipeline,
        trust_system_ca=trust_system_ca,
        chromium_low_memory=chromium_low_memory,
    )
    bridge_log = paths.logs_dir / f"bridge-{session_id}.log"
    print(f"Starting bridge -> log {bridge_log}", flush=True)

    notice = resume_notice(session_id, paths.meetings_root)
    if notice:
        print(notice, flush=True)

    try:
        log_fh = open_rotating_log(bridge_log)
    except OSError as exc:
        print(disk_full(exc, path=str(bridge_log)).format(), flush=True)
        server.shutdown()
        return 2

    try:
        bridge = subprocess.Popen(
            bridge_cmd,
            cwd=str(paths.bridge),
            env=env,
            stdout=log_fh,
            stderr=subprocess.STDOUT,
        )
    except OSError as exc:
        log_fh.close()
        server.shutdown()
        print(chromium_blocked(exc).format(), flush=True)
        return 2

    register = getattr(pipeline, "register_child_root", None)
    if callable(register):
        register(getattr(bridge, "pid", None))

    stop_flag = threading.Event()
    console_closed = threading.Event()
    prev_handlers = _install_stop_signals(stop_flag)

    def _on_console_close() -> None:
        # Set the flag first so a concurrent finally-block does not join ASR.
        if console_closed.is_set():
            return
        console_closed.set()
        emergency_flush(
            pipeline,
            store,
            write_protocol_fn,
            provider=protocol_provider,
        )

    uninstall_close = install_windows_console_close(_on_console_close)
    try:
        exit_code, bridge_died = _wait_bridge(bridge, stop_flag)
    finally:
        uninstall_close()
        _restore_stop_signals(*prev_handlers)
        _shutdown_bridge(bridge, log_fh)
        _finish_unless_console_closed(pipeline, console_closed)
        server.shutdown()
        if not console_closed.is_set() and write_protocol_fn is not None:
            try:
                write_protocol_fn(store, provider=protocol_provider)
                print(f"Wrote protocol to {store.protocol_md_path}", flush=True)
            except Exception as exc:  # noqa: BLE001
                print(f"Protocol write skipped: {type(exc).__name__}: {exc}", flush=True)
        note = (
            " (bridge crash — частичная расшифровка сохранена)"
            if bridge_died
            else ""
        )
        print(
            f"Live stopped{note}. Transcript: {store.transcript_md_path}\n"
            f"Bridge log: {bridge_log}",
            flush=True,
        )
    return int(exit_code or 0)


DEFAULT_MAX_QUEUED_AUDIO_SECONDS = 300.0
# Hard ceiling so a typo (1e12) cannot allocate unbounded backlog accounting.
MAX_QUEUED_AUDIO_SECONDS_CAP = 86_400.0  # 24 h


def _warn_max_queued(message: str) -> None:
    print(f"jazz-scribe: {message}", file=sys.stderr, flush=True)


def parse_cli_max_queued_audio_seconds(raw: str) -> float:
    """argparse type for ``--max-queued-audio-seconds`` (reject ≤0 / non-finite)."""
    import argparse
    import math

    try:
        value = float(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"--max-queued-audio-seconds must be a number > 0, got {raw!r}"
        ) from exc
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError(
            f"--max-queued-audio-seconds must be > 0 (got {value}); "
            "0/negative would disable the queue limit"
        )
    if value > MAX_QUEUED_AUDIO_SECONDS_CAP:
        _warn_max_queued(
            f"--max-queued-audio-seconds={value:g} clamped to "
            f"{MAX_QUEUED_AUDIO_SECONDS_CAP:g}"
        )
        return MAX_QUEUED_AUDIO_SECONDS_CAP
    return float(value)


def _resolve_max_queued_audio_seconds(cli_value: float | None) -> float:
    """CLI wins (already validated); else env; else default 300.

    Env ``0`` / negative / non-numeric → fallback **300** with stderr warning
    (never silently disable the overflow limit on the live path).
    """
    import math

    if cli_value is not None:
        value = float(cli_value)
        if not math.isfinite(value) or value <= 0:
            raise ValueError(
                f"max_queued_audio_seconds must be > 0 for live (got {value})"
            )
        if value > MAX_QUEUED_AUDIO_SECONDS_CAP:
            _warn_max_queued(
                f"max_queued_audio_seconds={value:g} clamped to "
                f"{MAX_QUEUED_AUDIO_SECONDS_CAP:g}"
            )
            return MAX_QUEUED_AUDIO_SECONDS_CAP
        return value

    raw = os.environ.get("JAZZ_MAX_QUEUED_AUDIO_SECONDS", "").strip()
    if not raw:
        return DEFAULT_MAX_QUEUED_AUDIO_SECONDS
    try:
        value = float(raw)
    except ValueError:
        _warn_max_queued(
            f"JAZZ_MAX_QUEUED_AUDIO_SECONDS={raw!r} is not a number; "
            f"using default {DEFAULT_MAX_QUEUED_AUDIO_SECONDS:g}"
        )
        return DEFAULT_MAX_QUEUED_AUDIO_SECONDS
    if not math.isfinite(value) or value <= 0:
        _warn_max_queued(
            f"JAZZ_MAX_QUEUED_AUDIO_SECONDS={raw!r} must be > 0; "
            f"using default {DEFAULT_MAX_QUEUED_AUDIO_SECONDS:g}"
        )
        return DEFAULT_MAX_QUEUED_AUDIO_SECONDS
    if value > MAX_QUEUED_AUDIO_SECONDS_CAP:
        _warn_max_queued(
            f"JAZZ_MAX_QUEUED_AUDIO_SECONDS={value:g} clamped to "
            f"{MAX_QUEUED_AUDIO_SECONDS_CAP:g}"
        )
        return MAX_QUEUED_AUDIO_SECONDS_CAP
    return float(value)


def run_live(
    *,
    asr_config: AsrConfig,
    meeting_id: str | None = None,
    host: str = "127.0.0.1",
    port: int = 8765,
    window_seconds: float = 20.0,
    app_home: Path | None = None,
    mock: bool = False,
    headed: bool = False,
    protocol_provider: str = "none",
    write_protocol_fn=None,
    polish=None,
    trust_system_ca: bool = False,
    room_url: str | None = None,
    no_ask_url: bool = False,
    max_queued_audio_seconds: float | None = None,
    chromium_low_memory: bool = False,
) -> int:
    """Start ingest + bridge; stop on Ctrl+C or bridge exit; write protocol."""
    paths = resolve_live_paths(app_home)
    paths.meetings_root.mkdir(parents=True, exist_ok=True)
    paths.logs_dir.mkdir(parents=True, exist_ok=True)

    bad = _probe_live_writable(paths)
    if bad is not None:
        return bad
    _load_live_env(paths)

    # Single source for this process: CLI / interactive / .env → JAZZ_ROOM_URL
    # before preflight, check_live_secrets, allocate_session_id, bridge spawn.
    from jazz_scribe.room_url import resolve_and_apply_room_url

    resolve_and_apply_room_url(
        cli_url=room_url,
        mock=mock,
        no_ask_url=no_ask_url,
    )

    asr_bad = _ensure_live_asr_deps(asr_config, paths.home)
    if asr_bad is not None:
        return asr_bad

    # Lightweight preflight: warnings only; hard fail still blocks live start.
    if os.environ.get("JAZZ_SKIP_PREFLIGHT", "").strip().lower() not in {
        "1",
        "true",
        "yes",
    }:
        from jazz_scribe.preflight import print_live_preflight_warnings

        pre_bad = print_live_preflight_warnings(
            app_home=paths.home,
            asr=asr_config,
            mock=mock,
        )
        if pre_bad is not None:
            return pre_bad

    missing = check_live_secrets(mock=mock)
    if missing:
        from jazz_scribe.errors_ru import missing_sdk_key

        print(
            "Не заданы обязательные секреты/env (пропишите в .env; значения не логируются):",
            flush=True,
        )
        for name in missing:
            print(f"  - {name}", flush=True)
        if any("JAZZ_SDK_KEY" in m for m in missing):
            print(f"  → {missing_sdk_key().hint}", flush=True)
        else:
            print(
                "  → Добавьте JAZZ_ROOM_URL или JAZZ_ROOM_ID + JAZZ_ROOM_PASSWORD. "
                "Проверка без комнаты: jazz-scribe live --mock. "
                "См. docs/live-operator-runbook-ru.md.",
                flush=True,
            )
        return 2

    if trust_system_ca:
        # The bridge's own TLS handshake hits the same corporate root, so set it
        # process-wide before the child inherits the environment.
        os.environ["NODE_USE_SYSTEM_CA"] = "1"
        print(
            "TLS: trusting the Windows certificate store (--trust-system-ca)",
            flush=True,
        )

    if not mock:
        ensure_browser_bundle(paths)
        ensure_chromium(paths, trust_system_ca=trust_system_ca)

    from jazz_scribe.asr.runtime_memory import env_chromium_low_memory

    low_mem = bool(chromium_low_memory) or env_chromium_low_memory()
    queued = _resolve_max_queued_audio_seconds(max_queued_audio_seconds)

    prepared = _prepare_live_session(
        asr_config=asr_config,
        meeting_id=meeting_id,
        host=host,
        port=port,
        window_seconds=window_seconds,
        paths=paths,
        mock=mock,
        polish=polish,
        max_queued_audio_seconds=queued,
    )
    if isinstance(prepared, int):
        return prepared
    session_id, store, pipeline, server = prepared
    return _run_bridge_session(
        paths=paths,
        session_id=session_id,
        store=store,
        pipeline=pipeline,
        server=server,
        host=host,
        port=port,
        mock=mock,
        headed=headed,
        protocol_provider=protocol_provider,
        write_protocol_fn=write_protocol_fn,
        trust_system_ca=trust_system_ca,
        chromium_low_memory=low_mem,
    )
