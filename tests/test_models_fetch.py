"""Model manifest fetch into models/ (M4)."""

from __future__ import annotations

import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from jazz_scribe.cli import main
from jazz_scribe.models_fetch import fetch_models, load_manifest


def _serve(content: bytes) -> tuple[HTTPServer, str]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            self.send_response(200)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, format: str, *args) -> None:  # noqa: A003
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    return server, f"http://{host}:{port}/fixture.bin"


def test_fetch_models_writes_and_verifies_sha(tmp_path: Path) -> None:
    payload = b"jazz-scribe-smoke-model-v1"
    digest = hashlib.sha256(payload).hexdigest()
    server, url = _serve(payload)
    try:
        models_dir = tmp_path / "models"
        manifest = {
            "version": 1,
            "profiles": {
                "smoke": [
                    {
                        "id": "smoke-fixture",
                        "url": url,
                        "sha256": digest,
                        "path": "smoke/fixture.bin",
                        "bytes": len(payload),
                    }
                ]
            },
        }
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        paths = fetch_models(profile="smoke", models_dir=models_dir, manifest_path=manifest_path)
        assert len(paths) == 1
        out = paths[0]
        assert out.is_file()
        assert out.read_bytes() == payload
        assert hashlib.sha256(out.read_bytes()).hexdigest() == digest
    finally:
        server.shutdown()


def test_fetch_models_rejects_bad_hash(tmp_path: Path) -> None:
    server, url = _serve(b"wrong")
    try:
        models_dir = tmp_path / "models"
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(
            json.dumps(
                {
                    "version": 1,
                    "profiles": {
                        "smoke": [
                            {
                                "id": "x",
                                "url": url,
                                "sha256": "0" * 64,
                                "path": "smoke/x.bin",
                            }
                        ]
                    },
                }
            ),
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="sha256"):
            fetch_models(profile="smoke", models_dir=models_dir, manifest_path=manifest_path)
    finally:
        server.shutdown()


def test_fetch_models_rejects_path_traversal(tmp_path: Path) -> None:
    """Manifest path must stay under models_dir (no zip-slip / .. escape)."""
    payload = b"evil-outside-models"
    digest = hashlib.sha256(payload).hexdigest()
    server, url = _serve(payload)
    try:
        models_dir = tmp_path / "models"
        models_dir.mkdir()
        escape = tmp_path / "escape.bin"
        assert not escape.exists()
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(
            json.dumps(
                {
                    "version": 1,
                    "profiles": {
                        "evil": [
                            {
                                "id": "escape",
                                "url": url,
                                "sha256": digest,
                                "path": "../escape.bin",
                            }
                        ]
                    },
                }
            ),
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="path"):
            fetch_models(
                profile="evil",
                models_dir=models_dir,
                manifest_path=manifest_path,
            )
        assert not escape.exists()
        assert not any(models_dir.rglob("*.bin"))
    finally:
        server.shutdown()


@pytest.mark.parametrize("bad_path", [".", "./", "foo/.", "foo/./bar", "a//b", "../x"])
def test_fetch_models_rejects_dot_and_empty_segments(
    tmp_path: Path, bad_path: str
) -> None:
    from jazz_scribe.models_fetch import _safe_model_path

    models_dir = tmp_path / "models"
    models_dir.mkdir()
    with pytest.raises(ValueError, match="path"):
        _safe_model_path(models_dir, bad_path)
    assert not (tmp_path / "models.partial").exists()


def test_fetch_models_rejects_non_loopback_http(tmp_path: Path) -> None:
    from jazz_scribe.models_fetch import _require_safe_download_url

    with pytest.raises(ValueError, match="https"):
        _require_safe_download_url("http://evil.example/model.bin")
    # Loopback HTTP remains allowed for local fixtures / CI.
    _require_safe_download_url("http://127.0.0.1:9/fixture.bin")
    _require_safe_download_url("https://cdn.example/model.bin")


def test_fetch_models_rejects_http_downgrade_redirect(tmp_path: Path) -> None:
    """https/loopback start URL must not follow a cleartext remote redirect."""
    payload = b"should-not-download"

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/start":
                self.send_response(302)
                self.send_header("Location", "http://evil.example/model.bin")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args) -> None:  # noqa: A003
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    url = f"http://{host}:{port}/start"
    try:
        models_dir = tmp_path / "models"
        manifest_path = tmp_path / "manifest.json"
        digest = hashlib.sha256(payload).hexdigest()
        manifest_path.write_text(
            json.dumps(
                {
                    "version": 1,
                    "profiles": {
                        "smoke": [
                            {
                                "id": "redir",
                                "url": url,
                                "sha256": digest,
                                "path": "smoke/redir.bin",
                            }
                        ]
                    },
                }
            ),
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="https"):
            fetch_models(
                profile="smoke",
                models_dir=models_dir,
                manifest_path=manifest_path,
            )
        assert not (models_dir / "smoke" / "redir.bin").exists()
    finally:
        server.shutdown()


def test_load_packaged_manifest() -> None:
    root = Path(__file__).resolve().parents[1]
    manifest = load_manifest(root / "packaging" / "models.manifest.json")
    assert "smoke" in manifest["profiles"]
    assert "fast" in manifest["profiles"]
    assert manifest["whisper_models"]["balanced"] == "medium"
    assert manifest["whisper_models"]["quality"] == "large-v3-turbo"
    assert manifest["gigaam_models"]["balanced"] == "v2_rnnt"
    assert manifest["ram_estimates_mb"]["balanced"] >= 2000
    assert manifest["ram_estimates_mb"]["quality"] >= 5000
    assert manifest["disk_estimates_mb"]["balanced"] >= manifest["disk_estimates_mb"]["fast"]


def test_profile_size_hint_is_cp1252_safe() -> None:
    from jazz_scribe.models_fetch import profile_size_hint

    root = Path(__file__).resolve().parents[1]
    manifest = load_manifest(root / "packaging" / "models.manifest.json")
    hint = profile_size_hint(manifest, "balanced")
    hint.encode("cp1252")  # Windows cmd default; must not raise


def test_fetch_models_retries_then_succeeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = b"retry-ok-payload-v1"
    digest = hashlib.sha256(payload).hexdigest()
    state = {"n": 0}
    # Avoid 1s+2s backoff sleeps — only exercise retry logic.
    monkeypatch.setattr("jazz_scribe.models_fetch.time.sleep", lambda _s: None)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            state["n"] += 1
            if state["n"] < 3:
                self.send_response(503)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args) -> None:  # noqa: A003
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    url = f"http://{host}:{port}/fixture.bin"
    try:
        models_dir = tmp_path / "models"
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(
            json.dumps(
                {
                    "version": 1,
                    "profiles": {
                        "smoke": [
                            {
                                "id": "retry",
                                "url": url,
                                "sha256": digest,
                                "path": "smoke/retry.bin",
                            }
                        ]
                    },
                }
            ),
            encoding="utf-8",
        )
        paths = fetch_models(
            profile="smoke",
            models_dir=models_dir,
            manifest_path=manifest_path,
            timeout_s=5.0,
            max_attempts=5,
        )
        assert paths[0].read_bytes() == payload
        assert state["n"] >= 3
    finally:
        server.shutdown()


def test_fetch_models_cli(tmp_path: Path, monkeypatch) -> None:
    payload = b"cli-smoke"
    digest = hashlib.sha256(payload).hexdigest()
    server, url = _serve(payload)
    try:
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(
            json.dumps(
                {
                    "version": 1,
                    "profiles": {
                        "smoke": [
                            {
                                "id": "cli",
                                "url": url,
                                "sha256": digest,
                                "path": "smoke/cli.bin",
                            }
                        ]
                    },
                }
            ),
            encoding="utf-8",
        )
        monkeypatch.chdir(tmp_path)
        assert (
            main(
                [
                    "fetch-models",
                    "--profile",
                    "smoke",
                    "--models-dir",
                    str(tmp_path / "models"),
                    "--manifest",
                    str(manifest_path),
                ]
            )
            == 0
        )
        assert (tmp_path / "models" / "smoke" / "cli.bin").is_file()
    finally:
        server.shutdown()
