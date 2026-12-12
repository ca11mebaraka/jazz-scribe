"""T1–T11: portable Ollama install/serve/pull (mocked network, no keys).

T12/T13 are field-only — see docs/verification/llm-ollama-portable-windows-field-template-ru.md
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from jazz_scribe.cli import main
from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.ollama_runtime import (
    DEFAULT_MODEL,
    install_ollama,
    is_placeholder_manifest,
    is_placeholder_sha,
    load_ollama_manifest,
    parse_pull_progress,
    pull_model,
    require_loopback_host,
    resolve_ollama_paths,
    safe_extract_zip,
    serve_ollama,
    status_ollama,
    stop_ollama,
)
from jazz_scribe.llm.providers.http_util import post_json
from jazz_scribe.models_fetch import _require_safe_download_url


def _repo_manifest() -> Path:
    return Path(__file__).resolve().parents[1] / "packaging" / "ollama.manifest.json"


def _make_zip(payload_name: str = "ollama.exe", content: bytes = b"fake-ollama") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(payload_name, content)
    return buf.getvalue()


def _serve_bytes(content: bytes) -> tuple[HTTPServer, str]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            self.send_response(200)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A003
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    return server, f"http://{host}:{port}/ollama.zip"


# --- T1 ---


def test_t1_manifest_url_safety_rejects_remote_http() -> None:
    with pytest.raises(ValueError, match="https"):
        _require_safe_download_url("http://evil.example/ollama.zip")
    # HTTPS and loopback HTTP OK
    assert _require_safe_download_url("https://github.com/ollama/ollama/releases/x.zip")
    assert _require_safe_download_url("http://127.0.0.1:9/x.zip")


def test_packaged_manifest_is_explicit_placeholder() -> None:
    """Pin must stay placeholder until owner fills real sha on a networked machine."""
    data = load_ollama_manifest(_repo_manifest())
    assert is_placeholder_sha(str(data["sha256"]))
    assert is_placeholder_manifest(data)
    assert data.get("pin_status") == "unfilled"


# --- T2 ---


def test_t2_zip_slip_rejected(tmp_path: Path) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../evil.exe", b"nope")
        zf.writestr("ollama.exe", b"ok")
    dest = tmp_path / "out"
    dest.mkdir()
    zpath = tmp_path / "bad.zip"
    zpath.write_bytes(buf.getvalue())
    with pytest.raises(ValueError, match="zip-slip|unsafe"):
        safe_extract_zip(zpath, dest)
    assert not (tmp_path / "evil.exe").exists()
    assert not list(dest.rglob("evil.exe"))


# --- T3 ---


def test_t3_sha256_mismatch_fails_install(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JAZZ_SCRIBE_HOME", str(tmp_path))
    payload = _make_zip()
    server, url = _serve_bytes(payload)
    try:
        bad = {
            "version": "test",
            "url": url,
            "sha256": "0" * 64,
            "exe_relpath": "ollama.exe",
            "pin_status": "filled",
        }
        man = tmp_path / "m.json"
        man.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(ValueError, match="sha256"):
            install_ollama(app_home=tmp_path, manifest_path=man)
        state = (tmp_path / "runtime" / "ollama" / "INSTALL_STATE").read_text(encoding="utf-8")
        assert state.startswith("failed") or "failed" in state
    finally:
        server.shutdown()


def test_install_ok_with_fixture_zip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JAZZ_SCRIBE_HOME", str(tmp_path))
    content = b"fake-ollama-bin-v1"
    payload = _make_zip("ollama.exe", content)
    digest = hashlib.sha256(payload).hexdigest()
    server, url = _serve_bytes(payload)
    try:
        man = tmp_path / "m.json"
        man.write_text(
            json.dumps(
                {
                    "version": "fixture-1",
                    "url": url,
                    "sha256": digest,
                    "size_bytes": len(payload),
                    "exe_relpath": "ollama.exe",
                    "pin_status": "filled",
                }
            ),
            encoding="utf-8",
        )
        paths = install_ollama(app_home=tmp_path, manifest_path=man)
        assert paths.bin_path.is_file()
        assert paths.bin_path.read_bytes() == content
        assert paths.install_state.read_text(encoding="utf-8").startswith("ok")
        assert paths.version_file.read_text(encoding="utf-8").strip() == "fixture-1"
    finally:
        server.shutdown()


def test_placeholder_manifest_refuses_install(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("JAZZ_SCRIBE_HOME", str(tmp_path))
    with pytest.raises(ValueError, match="PLACEHOLDER|пина"):
        install_ollama(app_home=tmp_path, manifest_path=_repo_manifest())


# --- T4 / T5 already in test_llm_protocol; keep smoke here ---


def test_t4_gigachat_without_allow_cloud() -> None:
    cfg = LlmConfig(provider="gigachat", allow_cloud=False)
    with pytest.raises(ValueError, match="allow_cloud"):
        cfg.validate()


def test_t5_remote_openai_without_allow_cloud() -> None:
    cfg = LlmConfig(
        provider="openai_compatible",
        allow_cloud=False,
        base_url="https://api.example.com/v1",
    )
    with pytest.raises(ValueError, match="allow_cloud"):
        cfg.validate()


# --- T6 ---


def test_t6_protocol_builder_llm_fail_extractive() -> None:
    from jazz_scribe.llm import ProtocolBuilder
    from jazz_scribe.llm.types import CompletionRequest, CompletionResult

    class Boom:
        name = "ollama"

        def complete(self, request: CompletionRequest) -> CompletionResult:
            raise RuntimeError("down")

    cfg = LlmConfig(provider="ollama", base_url="http://127.0.0.1:9")
    protocol = ProtocolBuilder(cfg, provider=Boom()).build(
        transcript_lines=["[t] Алиса: Решили перенести дедлайн"],
        participants=[{"name": "Алиса"}],
    )
    assert protocol.meta["mode"] == "extractive"
    assert protocol.meta.get("warnings")


# --- T7 ---


def test_t7_post_json_log_has_no_authorization(caplog: pytest.LogCaptureFixture) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            self.rfile.read(length)
            body = b'{"ok":true}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A003
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    secret = "super-secret-key-do-not-log"
    try:
        with caplog.at_level(logging.INFO, logger="jazz_scribe.llm.http"):
            post_json(
                f"http://127.0.0.1:{port}/v1/chat/completions",
                {"model": "x"},
                headers={"Authorization": f"Bearer {secret}"},
                retries=0,
            )
        blob = " ".join(r.getMessage() for r in caplog.records)
        assert secret not in blob
        assert "Authorization" not in blob
        assert "Bearer" not in blob
    finally:
        server.shutdown()


# --- T8 ---


def test_t8_ollama_status_when_nothing_listening(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("JAZZ_SCRIBE_HOME", str(tmp_path))
    # Use unlikely port via host override
    monkeypatch.setenv("JAZZ_OLLAMA_HOST", "127.0.0.1:1")
    code = main(["llm", "ollama-status", "--app-home", str(tmp_path)])
    out = capsys.readouterr().out
    assert code != 0
    assert "не слушает" in out or "Ollama" in out


@pytest.mark.parametrize(
    "ok_host",
    [
        "127.0.0.1",
        "127.0.0.1:11434",
        "localhost",
        "localhost:11434",
        "http://127.0.0.1:11434",
        "http://localhost:11434",
        "::1",
        "[::1]:11434",
        "http://[::1]:11434",
    ],
)
def test_loopback_host_accepted(ok_host: str) -> None:
    assert require_loopback_host(ok_host) == ok_host


@pytest.mark.parametrize(
    "bad_host",
    [
        "0.0.0.0",
        "0.0.0.0:11434",
        "http://0.0.0.0:11434",
        "192.168.1.10:11434",
        "10.0.0.5",
        "8.8.8.8:11434",
        "example.com",
        "example.com:11434",
        "http://evil.example/v1",
        "ollama.local",
    ],
)
def test_non_loopback_host_rejected(bad_host: str) -> None:
    with pytest.raises(ValueError, match="loopback|0\\.0\\.0\\.0|JAZZ_OLLAMA_HOST"):
        require_loopback_host(bad_host)


def test_serve_rejects_non_loopback_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("JAZZ_SCRIBE_HOME", str(tmp_path))
    monkeypatch.setenv("JAZZ_OLLAMA_HOST", "0.0.0.0:11434")
    runtime = tmp_path / "runtime" / "ollama"
    runtime.mkdir(parents=True)
    (runtime / "ollama").write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="loopback|0\\.0\\.0\\.0"):
        serve_ollama(app_home=tmp_path, wait_s=1.0)


def test_paths_host_rejects_external_ip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("JAZZ_SCRIBE_HOME", str(tmp_path))
    monkeypatch.setenv("OLLAMA_HOST", "203.0.113.9:11434")
    paths = resolve_ollama_paths(tmp_path)
    with pytest.raises(ValueError, match="loopback"):
        _ = paths.host


# --- T9 ---


def test_t9_pull_progress_parser_and_mock_stream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "50.0%" in parse_pull_progress(
        {"status": "downloading", "completed": 50, "total": 100}
    )

    events = [
        {"status": "pulling", "digest": "sha256:abc"},
        {"status": "downloading", "completed": 10, "total": 100},
        {"status": "success"},
    ]
    ndjson = ("\n".join(json.dumps(e) for e in events) + "\n").encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path.startswith("/api/tags"):
                body = json.dumps(
                    {"models": [{"name": "qwen2.5:1.5b-instruct-q4_K_M"}]}
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            self.rfile.read(length)
            assert self.path.startswith("/api/pull")
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Content-Length", str(len(ndjson)))
            self.end_headers()
            self.wfile.write(ndjson)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A003
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("JAZZ_SCRIBE_HOME", str(tmp_path))
    lines: list[str] = []
    try:
        receipt = pull_model(
            DEFAULT_MODEL,
            app_home=tmp_path,
            base_url=f"http://127.0.0.1:{port}",
            on_progress=lines.append,
        )
        assert receipt["model"] == DEFAULT_MODEL
        assert (tmp_path / "models" / "ollama" / "PULL_RECEIPT.json").is_file()
        assert any("10.0%" in x or "downloading" in x for x in lines)
    finally:
        server.shutdown()


# --- T10 ---


def test_t10_serve_pid_and_stop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from jazz_scribe.llm import ollama_runtime as mod

    monkeypatch.setenv("JAZZ_SCRIBE_HOME", str(tmp_path))
    monkeypatch.setenv("JAZZ_OLLAMA_HOST", "127.0.0.1:11434")
    runtime = tmp_path / "runtime" / "ollama"
    runtime.mkdir(parents=True)
    fake_bin = runtime / ("ollama.exe" if os.name == "nt" else "ollama")
    if os.name == "nt":
        # Minimal runnable stub: cmd that waits (serve only needs a live PID).
        fake_bin.write_bytes(b"MZ")  # not used — Popen patched below
    else:
        fake_bin.write_text("#!/bin/sh\nexec sleep 60\n", encoding="utf-8")
        fake_bin.chmod(0o755)

    ready = {"ok": False}

    def probe(base_url: str, *, timeout_s: float = 3.0):
        return {"models": []} if ready["ok"] else None

    real_popen = mod.subprocess.Popen

    def popen_wrap(*a, **kw):
        # Always start a real sleep process so stop can signal it.
        proc = real_popen(
            [sys.executable, "-c", "import time; time.sleep(60)"],
            stdout=kw.get("stdout"),
            stderr=kw.get("stderr"),
            stdin=kw.get("stdin"),
            start_new_session=True,
        )
        ready["ok"] = True
        return proc

    monkeypatch.setattr(mod, "probe_ollama", probe)
    monkeypatch.setattr(mod.subprocess, "Popen", popen_wrap)

    st = serve_ollama(app_home=tmp_path, wait_s=5.0)
    assert (runtime / "ollama.pid").is_file()
    assert st.pid is not None or st.running
    stop_ollama(app_home=tmp_path)
    assert not (runtime / "ollama.pid").exists()
    ready["ok"] = False  # probe silent after stop
    final = status_ollama(app_home=tmp_path)
    assert final.running is False


# --- T11 ---


def test_t11_cli_help_lists_llm_subcommands(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["llm", "--help"])
    out = capsys.readouterr().out
    assert code == 0
    for name in (
        "ollama-install",
        "ollama-serve",
        "ollama-stop",
        "ollama-status",
        "pull",
    ):
        assert name in out


@pytest.mark.parametrize(
    "argv",
    [
        ["llm", "ollama-install", "--help"],
        ["llm", "pull", "--help"],
    ],
)
def test_t11_nested_help_ok(argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    assert main(argv) == 0
    assert "usage:" in capsys.readouterr().out.lower()


# Field markers (T12/T13) — not executed in CI


def test_t12_t13_field_only_documented() -> None:
    template = (
        Path(__file__).resolve().parents[1]
        / "docs"
        / "verification"
        / "llm-ollama-portable-windows-field-template-ru.md"
    )
    assert template.is_file()
    text = template.read_text(encoding="utf-8")
    assert "T12" in text and "T13" in text
    assert "полевые" in text.lower() or "field" in text.lower() or "не gate" in text.lower()


def test_release_required_paths_exclude_ollama_binary() -> None:
    """Nit #3 from review: full-zip must not require runtime/ollama binary."""
    root = Path(__file__).resolve().parents[1]
    verify_src = (root / "scripts" / "verify_release_zip.py").read_text(encoding="utf-8")
    assert "packaging/ollama.manifest.json" in verify_src
    assert "runtime/ollama/ollama.exe" not in verify_src
    pkg = (root / "scripts" / "package-windows.ps1").read_text(encoding="utf-8")
    assert "ollama.manifest.json" in pkg
    assert "runtime/ollama/ollama.exe" not in pkg
    # Copy is manifest-only; binary fetch is CLI install.
    assert "llm ollama-install" in pkg or "ollama.manifest.json" in pkg


# --- Windows: os.kill(pid, 0) == CTRL_C_EVENT (acceptance #230 / CI KeyboardInterrupt) ---


def test_pid_alive_never_uses_os_kill_on_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    from jazz_scribe.llm import ollama_runtime as mod

    def _boom(*_a, **_kw):
        raise AssertionError("os.kill must not be used for liveness on Windows")

    monkeypatch.setattr(mod, "_is_windows", lambda: True)
    monkeypatch.setattr(mod, "_pid_alive_windows", lambda pid: pid == 4242)
    monkeypatch.setattr(mod.os, "kill", _boom)
    assert mod._pid_alive(4242) is True
    assert mod._pid_alive(4243) is False
    assert mod._pid_alive(0) is False


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 OpenProcess probe")
def test_pid_alive_windows_real_process() -> None:
    import subprocess

    from jazz_scribe.llm import ollama_runtime as mod

    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        stdin=subprocess.DEVNULL,
    )
    try:
        assert mod._pid_alive(proc.pid) is True
    finally:
        proc.kill()
        proc.wait(timeout=10)
    assert mod._pid_alive(proc.pid) is False