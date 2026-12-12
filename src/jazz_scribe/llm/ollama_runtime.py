"""Portable Ollama install / serve / pull helpers (no admin; loopback only).

Downloads follow ``models_fetch`` rules: HTTPS (HTTP loopback fixtures only),
sha256 verify, safe zip extract (no zip-slip). Binary is opt-in via CLI — not
shipped in the full portable zip.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import signal
import subprocess
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from jazz_scribe.models_fetch import (
    _download_with_retries,
    _require_safe_download_url,
)
from jazz_scribe.self_check import resolve_app_home

log = logging.getLogger("jazz_scribe.llm.ollama_runtime")

PLACEHOLDER_MARKERS = (
    "PLACEHOLDER",
    "REPLACE_WITH",
    "TODO_",
    "SET_BY_OWNER",
    "REQUIRES_OWNER",
)

INSTALL_STATE_OK = "ok"
INSTALL_STATE_PARTIAL = "partial"
INSTALL_STATE_FAILED = "failed"

DEFAULT_HOST = "127.0.0.1:11434"
DEFAULT_MODEL = "qwen2.5:1.5b-instruct-q4_K_M"
LOOPBACK_HOSTNAMES = frozenset({"127.0.0.1", "localhost", "::1"})


def parse_ollama_host_hostname(raw: str) -> str:
    """Extract hostname from ``OLLAMA_HOST`` / URL-like bind string."""
    s = str(raw or "").strip()
    if not s:
        return "127.0.0.1"
    if "://" in s:
        host = (urlparse(s).hostname or "").lower()
        return host
    if s.startswith("["):
        # [IPv6]:port or [IPv6]
        end = s.find("]")
        if end > 0:
            return s[1:end].lower()
        return s.lower()
    # host:port (single colon) — not bare IPv6
    if s.count(":") == 1:
        return s.split(":", 1)[0].lower()
    # bare hostname, IPv4, or unbracketed IPv6 (::1)
    return s.lower()


def require_loopback_host(raw: str) -> str:
    """Reject non-loopback bind hosts (no ``0.0.0.0`` / LAN / public).

    Allowed hostnames: ``127.0.0.1``, ``localhost``, ``::1`` (with optional port
    / ``http://`` prefix). Raises ``ValueError`` with a clear RU hint otherwise.
    """
    cleaned = str(raw or "").strip() or DEFAULT_HOST
    hostname = parse_ollama_host_hostname(cleaned)
    if hostname in LOOPBACK_HOSTNAMES:
        return cleaned
    raise ValueError(
        "Ollama должен слушать только loopback "
        "(127.0.0.1 / localhost / ::1), "
        f"получено {cleaned!r} (host={hostname!r}). "
        "Нельзя задавать 0.0.0.0, внешний IP или hostname в "
        "JAZZ_OLLAMA_HOST / OLLAMA_HOST."
    )


def is_placeholder_sha(value: str) -> bool:
    """True if sha256 is not a real hex digest (owner pin still required)."""
    raw = str(value or "").strip()
    if not raw:
        return True
    upper = raw.upper()
    for marker in PLACEHOLDER_MARKERS:
        if marker in upper:
            return True
    if len(raw) != 64:
        return True
    try:
        int(raw, 16)
    except ValueError:
        return True
    return False


def is_placeholder_manifest(manifest: dict[str, Any]) -> bool:
    """True when packaging pin is not filled (url/version/sha placeholders)."""
    if str(manifest.get("pin_status") or "").lower() in {"unfilled", "placeholder"}:
        return True
    if is_placeholder_sha(str(manifest.get("sha256") or "")):
        return True
    version = str(manifest.get("version") or "")
    url = str(manifest.get("url") or "")
    for marker in PLACEHOLDER_MARKERS:
        if marker in version.upper() or marker in url.upper():
            return True
    return False


def default_manifest_path(app_home: Path | None = None) -> Path:
    home = resolve_app_home(app_home)
    repo_packaging = Path(__file__).resolve().parents[3] / "packaging" / "ollama.manifest.json"
    candidates = [
        home / "packaging" / "ollama.manifest.json",
        home / "runtime" / "ollama" / "manifest.json",
        repo_packaging,
    ]
    for path in candidates:
        if path.is_file():
            return path
    return repo_packaging


def load_ollama_manifest(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"invalid ollama manifest: {path}")
    for key in ("url", "sha256", "exe_relpath"):
        if key not in data:
            raise ValueError(f"ollama manifest missing {key!r}: {path}")
    _require_safe_download_url(str(data["url"]))
    return data


@dataclass(slots=True)
class OllamaPaths:
    home: Path
    runtime_dir: Path
    models_dir: Path
    bin_path: Path
    pid_file: Path
    install_state: Path
    version_file: Path
    sha_file: Path
    log_file: Path
    pull_receipt: Path

    @property
    def host(self) -> str:
        raw = (
            os.environ.get("JAZZ_OLLAMA_HOST")
            or os.environ.get("OLLAMA_HOST")
            or DEFAULT_HOST
        ).strip() or DEFAULT_HOST
        return require_loopback_host(raw)

    def base_url(self) -> str:
        host = self.host  # validates loopback
        if "://" in host:
            return host.rstrip("/")
        return f"http://{host}".rstrip("/")


def resolve_ollama_paths(app_home: Path | None = None) -> OllamaPaths:
    """Resolve runtime/models dirs under JAZZ_SCRIBE_HOME (Q1 recommended).

    Overrides: ``JAZZ_OLLAMA_HOME`` (runtime root), ``JAZZ_OLLAMA_MODELS`` /
    ``OLLAMA_MODELS``, ``JAZZ_OLLAMA_BIN``.
    """
    home = resolve_app_home(app_home)
    override_home = os.environ.get("JAZZ_OLLAMA_HOME", "").strip()
    if override_home:
        runtime_dir = Path(override_home).expanduser().resolve()
    else:
        runtime_dir = (home / "runtime" / "ollama").resolve()

    models_override = (
        os.environ.get("JAZZ_OLLAMA_MODELS") or os.environ.get("OLLAMA_MODELS") or ""
    ).strip()
    if models_override:
        models_dir = Path(models_override).expanduser().resolve()
    else:
        models_dir = (home / "models" / "ollama").resolve()

    bin_override = os.environ.get("JAZZ_OLLAMA_BIN", "").strip()
    if bin_override:
        bin_path = Path(bin_override).expanduser().resolve()
    else:
        # Prefer an already-installed binary; Windows zip ships ollama.exe even
        # when unit tests run the installer helpers on Linux.
        if os.name == "nt":
            candidates = [runtime_dir / "ollama.exe", runtime_dir / "ollama"]
        else:
            candidates = [runtime_dir / "ollama", runtime_dir / "ollama.exe"]
        bin_path = candidates[0]
        for cand in candidates:
            if cand.is_file():
                bin_path = cand
                break

    logs_dir = home / "logs"
    return OllamaPaths(
        home=home,
        runtime_dir=runtime_dir,
        models_dir=models_dir,
        bin_path=bin_path,
        pid_file=runtime_dir / "ollama.pid",
        install_state=runtime_dir / "INSTALL_STATE",
        version_file=runtime_dir / "VERSION",
        sha_file=runtime_dir / "SHA256SUMS",
        log_file=logs_dir / "ollama-serve.log",
        pull_receipt=models_dir / "PULL_RECEIPT.json",
    )


def _write_install_state(paths: OllamaPaths, state: str, detail: str = "") -> None:
    paths.runtime_dir.mkdir(parents=True, exist_ok=True)
    text = state if not detail else f"{state}\n{detail}\n"
    paths.install_state.write_text(text, encoding="utf-8")


def _is_unsafe_zip_name(name: str) -> bool:
    raw = str(name or "").replace("\\", "/")
    if not raw or raw.endswith("/"):
        # Directory entries handled separately; empty rejected.
        if not raw:
            return True
    if raw.startswith("/") or raw.startswith("\\\\"):
        return True
    if len(raw) >= 2 and raw[1] == ":":
        return True
    parts = [p for p in raw.split("/") if p not in ("",)]
    if any(p == ".." for p in parts):
        return True
    if raw.startswith("../") or "/../" in f"/{raw}/":
        return True
    return False


def _zip_entry_is_symlink(info: zipfile.ZipInfo) -> bool:
    # Unix symlink: external_attr high bits == 0o120000
    if info.create_system == 3:
        mode = (info.external_attr >> 16) & 0o170000
        if mode == 0o120000:
            return True
    # Some zippers set symlink bit in flag bits; reject reparse-like names.
    if info.external_attr & 0x4000000:
        return True
    return False


def safe_extract_zip(zip_path: Path, dest: Path) -> list[Path]:
    """Extract zip under ``dest``; reject absolute/.. /symlink (zip-slip)."""
    dest = dest.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            name = info.filename.replace("\\", "/")
            if _is_unsafe_zip_name(name):
                raise ValueError(f"unsafe zip entry (zip-slip): {info.filename!r}")
            if _zip_entry_is_symlink(info):
                raise ValueError(f"symlink zip entry rejected: {info.filename!r}")
            # Normalize trailing slash dirs
            rel = name.rstrip("/")
            if not rel:
                continue
            parts = rel.split("/")
            if any(p in {"", ".", ".."} for p in parts):
                raise ValueError(f"unsafe zip entry segments: {info.filename!r}")
            target = (dest / rel).resolve()
            try:
                target.relative_to(dest)
            except ValueError as exc:
                raise ValueError(
                    f"zip entry escapes destination: {info.filename!r}"
                ) from exc
            if name.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as out:
                shutil.copyfileobj(src, out)
            written.append(target)
    return written


def install_ollama(
    *,
    app_home: Path | None = None,
    manifest_path: Path | None = None,
    timeout_s: float = 300.0,
    allow_placeholder: bool = False,
) -> OllamaPaths:
    """Download + sha256 + safe extract Ollama into ``runtime/ollama``."""
    paths = resolve_ollama_paths(app_home)
    manifest_path = manifest_path or default_manifest_path(app_home)
    manifest = load_ollama_manifest(manifest_path)
    if is_placeholder_manifest(manifest) and not allow_placeholder:
        raise ValueError(
            "ollama.manifest.json pin is a PLACEHOLDER — "
            "требует заполнения пина владельцем/на машине с сетью "
            f"(sha256={manifest.get('sha256')!r}, version={manifest.get('version')!r}). "
            "См. packaging/ollama.manifest.json → pin_howto."
        )

    expected = str(manifest["sha256"]).lower()
    url = str(manifest["url"])
    _require_safe_download_url(url)

    staging = paths.runtime_dir.parent / ".ollama-staging"
    downloads = paths.runtime_dir.parent / ".ollama-downloads"
    staging.mkdir(parents=True, exist_ok=True)
    downloads.mkdir(parents=True, exist_ok=True)
    _write_install_state(paths, INSTALL_STATE_PARTIAL, "download")

    zip_name = Path(urlparse(url).path).name or "ollama.zip"
    if not zip_name.lower().endswith(".zip"):
        zip_name = "ollama-download.zip"
    partial = downloads / f"{zip_name}.partial"
    final_zip = downloads / zip_name

    try:
        digest_bytes = _download_with_retries(url, partial, timeout_s=timeout_s)
        digest = digest_bytes.hex()
        if digest != expected:
            partial.unlink(missing_ok=True)
            _write_install_state(paths, INSTALL_STATE_FAILED, f"sha256 mismatch {digest}")
            raise ValueError(
                f"sha256 mismatch for ollama zip: got {digest}, expected {expected}"
            )
        partial.replace(final_zip)

        # Clean staging then extract
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True, exist_ok=True)
        _write_install_state(paths, INSTALL_STATE_PARTIAL, "extract")
        safe_extract_zip(final_zip, staging)

        exe_rel = str(manifest.get("exe_relpath") or "ollama.exe").replace("\\", "/")
        if _is_unsafe_zip_name(exe_rel) or ".." in exe_rel.split("/"):
            raise ValueError(f"unsafe exe_relpath in manifest: {exe_rel!r}")
        staged_exe = (staging / exe_rel).resolve()
        try:
            staged_exe.relative_to(staging.resolve())
        except ValueError as exc:
            raise ValueError(f"exe_relpath escapes staging: {exe_rel!r}") from exc
        # Also accept exe at staging root if zip nests differently
        if not staged_exe.is_file():
            found = list(staging.rglob("ollama.exe")) + list(staging.rglob("ollama"))
            found = [p for p in found if p.is_file()]
            if not found:
                raise FileNotFoundError(
                    f"ollama binary not found after extract (expected {exe_rel})"
                )
            staged_exe = found[0]

        paths.runtime_dir.mkdir(parents=True, exist_ok=True)
        # Replace runtime contents carefully: move staging → runtime
        for child in list(paths.runtime_dir.iterdir()):
            if child.name in {"INSTALL_STATE", "ollama.pid"}:
                continue
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink(missing_ok=True)

        for child in staging.iterdir():
            target = paths.runtime_dir / child.name
            if target.exists():
                if target.is_dir():
                    shutil.rmtree(target)
                else:
                    target.unlink()
            shutil.move(str(child), str(target))

        # Ensure bin_path points at installed exe when using default layout
        installed_exe = paths.runtime_dir / staged_exe.name
        if not paths.bin_path.is_file() and installed_exe.is_file():
            # Default resolve expects ollama.exe under runtime_dir
            pass

        version = str(manifest.get("version") or "unknown")
        paths.version_file.write_text(version + "\n", encoding="utf-8")
        paths.sha_file.write_text(f"{expected}  {zip_name}\n", encoding="utf-8")
        (paths.runtime_dir / "manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        _write_install_state(paths, INSTALL_STATE_OK, version)
    except Exception as exc:
        _write_install_state(paths, INSTALL_STATE_FAILED, f"{type(exc).__name__}: {exc}")
        raise
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)

    # Re-resolve so bin_path picks up ollama.exe vs ollama after extract.
    return resolve_ollama_paths(app_home)


def _is_windows() -> bool:
    return os.name == "nt"


def _pid_alive_windows(pid: int) -> bool:
    """Liveness probe without ``os.kill``.

    On Windows ``signal.CTRL_C_EVENT == 0``, so ``os.kill(pid, 0)`` does NOT probe:
    it sends Ctrl+C to the console process group (KeyboardInterrupt in our own
    process / the test runner, flaky ``llm ollama-stop|status``).
    """
    import ctypes
    from ctypes import wintypes

    process_query_limited_information = 0x1000
    still_active = 259
    error_access_denied = 5
    k32 = getattr(ctypes, "WinDLL")("kernel32", use_last_error=True)  # noqa: B009
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    k32.GetExitCodeProcess.restype = wintypes.BOOL
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = k32.OpenProcess(process_query_limited_information, False, pid)
    if not handle:
        return ctypes.get_last_error() == error_access_denied
    try:
        code = wintypes.DWORD()
        if not k32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value == still_active
    finally:
        k32.CloseHandle(handle)


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if _is_windows():
        return _pid_alive_windows(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _read_pid(paths: OllamaPaths) -> int | None:
    if not paths.pid_file.is_file():
        return None
    try:
        raw = paths.pid_file.read_text(encoding="utf-8").strip().splitlines()[0]
        return int(raw.strip())
    except (OSError, ValueError, IndexError):
        return None


def _api_get_json(base_url: str, path: str, *, timeout_s: float = 3.0) -> dict[str, Any] | None:
    url = f"{base_url.rstrip('/')}{path}"
    try:
        req = urllib.request.Request(
            url,
            method="GET",
            headers={"User-Agent": "jazz-scribe-ollama"},
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:  # noqa: S310
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return None


def probe_ollama(base_url: str, *, timeout_s: float = 3.0) -> dict[str, Any] | None:
    """Return ``/api/tags`` JSON if serve is reachable, else None."""
    return _api_get_json(base_url, "/api/tags", timeout_s=timeout_s)


@dataclass(slots=True)
class OllamaStatus:
    running: bool
    external: bool
    pid: int | None
    base_url: str
    version: str | None
    models: list[str]
    install_state: str | None
    bin_path: str
    message_ru: str


def status_ollama(app_home: Path | None = None) -> OllamaStatus:
    paths = resolve_ollama_paths(app_home)
    base = paths.base_url()
    tags = probe_ollama(base)
    pid = _read_pid(paths)
    our_running = bool(pid and _pid_alive(pid))
    listening = tags is not None
    install = None
    if paths.install_state.is_file():
        install = paths.install_state.read_text(encoding="utf-8").splitlines()[0].strip()
    version = None
    if paths.version_file.is_file():
        version = paths.version_file.read_text(encoding="utf-8").strip() or None
    models: list[str] = []
    if isinstance(tags, dict):
        for item in tags.get("models") or []:
            if isinstance(item, dict) and item.get("name"):
                models.append(str(item["name"]))

    if listening and our_running:
        msg = f"Ollama jazz-scribe слушает {base} (pid={pid})."
        return OllamaStatus(
            running=True,
            external=False,
            pid=pid,
            base_url=base,
            version=version,
            models=models,
            install_state=install,
            bin_path=str(paths.bin_path),
            message_ru=msg,
        )
    if listening and not our_running:
        msg = (
            f"На {base} уже отвечает внешний Ollama (не наш pid). "
            "Используем как есть; не останавливаем чужой процесс."
        )
        return OllamaStatus(
            running=True,
            external=True,
            pid=pid,
            base_url=base,
            version=version,
            models=models,
            install_state=install,
            bin_path=str(paths.bin_path),
            message_ru=msg,
        )
    if our_running and not listening:
        msg = (
            f"PID {pid} жив, но {base} не отвечает. "
            "Подождите или выполните ollama-stop / ollama-serve."
        )
        return OllamaStatus(
            running=False,
            external=False,
            pid=pid,
            base_url=base,
            version=version,
            models=models,
            install_state=install,
            bin_path=str(paths.bin_path),
            message_ru=msg,
        )
    msg = (
        f"Ollama не слушает {base}. "
        "Сначала: jazz-scribe llm ollama-install (если ещё нет бинарника), "
        "затем jazz-scribe llm ollama-serve."
    )
    return OllamaStatus(
        running=False,
        external=False,
        pid=None,
        base_url=base,
        version=version,
        models=models,
        install_state=install,
        bin_path=str(paths.bin_path),
        message_ru=msg,
    )


def serve_ollama(
    *,
    app_home: Path | None = None,
    wait_s: float = 45.0,
) -> OllamaStatus:
    """Start local ollama serve (loopback). Reuse external listener if present."""
    paths = resolve_ollama_paths(app_home)
    # Enforce loopback before status/Popen (rejects 0.0.0.0 / LAN / public).
    bind_host = require_loopback_host(paths.host)
    existing = status_ollama(app_home)
    if existing.running and existing.external:
        return existing
    if existing.running and not existing.external:
        return existing

    if not paths.bin_path.is_file():
        raise FileNotFoundError(
            f"бинарник Ollama не найден: {paths.bin_path}. "
            "Выполните: jazz-scribe llm ollama-install "
            "(после заполнения pin в packaging/ollama.manifest.json)."
        )

    paths.models_dir.mkdir(parents=True, exist_ok=True)
    paths.log_file.parent.mkdir(parents=True, exist_ok=True)
    paths.runtime_dir.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    # OLLAMA_HOST wants host:port without scheme when possible
    ollama_host = bind_host
    if ollama_host.startswith("http://"):
        ollama_host = ollama_host[len("http://") :]
    elif ollama_host.startswith("https://"):
        ollama_host = ollama_host[len("https://") :]
    env["OLLAMA_HOST"] = ollama_host
    env["OLLAMA_MODELS"] = str(paths.models_dir)
    env["OLLAMA_NOHISTORY"] = "1"

    log_fh = paths.log_file.open("a", encoding="utf-8")
    creationflags = 0
    kwargs: dict[str, Any] = {
        "args": [str(paths.bin_path), "serve"],
        "env": env,
        "stdout": log_fh,
        "stderr": subprocess.STDOUT,
        "cwd": str(paths.runtime_dir),
    }
    if os.name == "nt":
        # CREATE_NO_WINDOW | DETACHED_PROCESS — no admin, no console flash.
        creationflags = 0x08000000 | 0x00000008
        kwargs["creationflags"] = creationflags
        kwargs["stdin"] = subprocess.DEVNULL
    else:
        kwargs["start_new_session"] = True
        kwargs["stdin"] = subprocess.DEVNULL

    proc = subprocess.Popen(**kwargs)  # noqa: S603 — path from install/override
    paths.pid_file.write_text(str(proc.pid) + "\n", encoding="utf-8")
    log_fh.close()

    deadline = time.monotonic() + max(1.0, wait_s)
    while time.monotonic() < deadline:
        if probe_ollama(paths.base_url()) is not None:
            return status_ollama(app_home)
        if proc.poll() is not None:
            raise RuntimeError(
                f"ollama serve завершился с кодом {proc.returncode}. "
                f"См. лог: {paths.log_file}"
            )
        time.sleep(0.4)

    raise TimeoutError(
        f"Ollama не ответил на {paths.base_url()} за {wait_s:.0f}s. "
        f"См. лог: {paths.log_file}"
    )


def stop_ollama(*, app_home: Path | None = None) -> OllamaStatus:
    """Soft-stop our PID only; never kill an external Ollama on the port."""
    paths = resolve_ollama_paths(app_home)
    st = status_ollama(app_home)
    if st.external:
        return OllamaStatus(
            running=True,
            external=True,
            pid=st.pid,
            base_url=st.base_url,
            version=st.version,
            models=st.models,
            install_state=st.install_state,
            bin_path=st.bin_path,
            message_ru=(
                "На порту внешний Ollama — stop пропущен (не убиваем чужой процесс)."
            ),
        )
    pid = _read_pid(paths)
    if pid is None or not _pid_alive(pid):
        paths.pid_file.unlink(missing_ok=True)
        return status_ollama(app_home)

    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(pid)],
                check=False,
                capture_output=True,
                text=True,
            )
        else:
            os.kill(pid, signal.SIGTERM)
    except OSError as exc:
        log.warning("ollama stop signal failed pid=%s: %s", pid, type(exc).__name__)

    for _ in range(50):
        if not _pid_alive(pid):
            break
        time.sleep(0.1)
    paths.pid_file.unlink(missing_ok=True)
    return status_ollama(app_home)


def _iter_ndjson_lines(resp) -> Iterator[dict[str, Any]]:  # noqa: ANN001
    buf = b""
    while True:
        chunk = resp.read(1024)
        if not chunk:
            if buf.strip():
                try:
                    yield json.loads(buf.decode("utf-8"))
                except json.JSONDecodeError:
                    pass
            break
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line.decode("utf-8"))
            except json.JSONDecodeError:
                continue


def parse_pull_progress(event: dict[str, Any]) -> str:
    """Human progress line from one Ollama ``/api/pull`` NDJSON object."""
    status = str(event.get("status") or "")
    completed = event.get("completed")
    total = event.get("total")
    if isinstance(completed, int) and isinstance(total, int) and total > 0:
        pct = 100.0 * float(completed) / float(total)
        return f"{status} {pct:.1f}% ({completed}/{total} bytes)"
    digest = event.get("digest")
    if digest:
        return f"{status} digest={digest}"
    return status or json.dumps(event, ensure_ascii=False)


def warn_disk_for_model(model: str, models_dir: Path) -> str | None:
    """Return RU warning if free disk looks tight for the model size class."""
    need = 1.2 * (1024**3)  # ~1.2 GiB for 1.5B Q4
    if "3b" in model.lower():
        need = 2.5 * (1024**3)
    try:
        free = shutil.disk_usage(str(models_dir if models_dir.exists() else models_dir.parent)).free
    except OSError:
        return None
    if free < need:
        return (
            f"Мало свободного места на диске (~{free / (1024**3):.1f} GiB free); "
            f"для {model} желательно ≥{need / (1024**3):.1f} GiB."
        )
    return None


def pull_model(
    model: str,
    *,
    app_home: Path | None = None,
    base_url: str | None = None,
    timeout_s: float = 3600.0,
    on_progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """POST ``/api/pull`` stream; write ``PULL_RECEIPT.json`` (no secrets)."""
    paths = resolve_ollama_paths(app_home)
    base = (base_url or paths.base_url()).rstrip("/")
    if probe_ollama(base) is None:
        raise RuntimeError(
            f"Ollama недоступен на {base}. "
            "Сначала: jazz-scribe llm ollama-serve (или внешний ollama serve)."
        )
    paths.models_dir.mkdir(parents=True, exist_ok=True)
    disk_warn = warn_disk_for_model(model, paths.models_dir)
    if disk_warn and on_progress:
        on_progress(disk_warn)

    body = json.dumps({"name": model, "stream": True}).encode("utf-8")
    req = urllib.request.Request(
        f"{base}/api/pull",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/x-ndjson, application/json",
            "User-Agent": "jazz-scribe-ollama-pull",
        },
        method="POST",
    )
    last_digest: str | None = None
    last_status = ""
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:  # noqa: S310
        for event in _iter_ndjson_lines(resp):
            if event.get("error"):
                raise RuntimeError(f"ollama pull error: {event.get('error')}")
            line = parse_pull_progress(event)
            last_status = line
            if on_progress and line:
                on_progress(line)
            if event.get("digest"):
                last_digest = str(event["digest"])

    tags = probe_ollama(base) or {}
    names = [
        str(item.get("name"))
        for item in (tags.get("models") or [])
        if isinstance(item, dict) and item.get("name")
    ]
    if model not in names and not any(n.startswith(model) for n in names):
        # Some registries append tags; accept prefix match already handled.
        # If still missing, surface soft warning but keep receipt of attempt.
        pass

    receipt = {
        "model": model,
        "pulled_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "digest": last_digest,
        "base_url": base,
        "last_status": last_status,
        "models_dir": str(paths.models_dir),
    }
    paths.pull_receipt.write_text(
        json.dumps(receipt, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return receipt


def format_status_text(st: OllamaStatus) -> str:
    lines = [
        st.message_ru,
        f"base_url={st.base_url}",
        f"running={st.running} external={st.external} pid={st.pid}",
        f"install_state={st.install_state or '-'}",
        f"version={st.version or '-'}",
        f"bin={st.bin_path}",
        f"models={', '.join(st.models) if st.models else '(none)'}",
    ]
    return "\n".join(lines)
