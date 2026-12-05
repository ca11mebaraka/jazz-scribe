"""HTTP client for Selectel AI Gateway ``/v1/decisions`` (TypeSafe-native body).

Jev is a decision model: ``state`` + named ``questions`` → probability answers.
It is not available on ``/chat/completions`` (HTTP 422 ``model_inactive``).
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from jazz_scribe.jev.config import JevConfig


class JevClientError(RuntimeError):
    """Raised when the decisions API call fails (no secret values in message)."""


@dataclass
class JevDecisionResult:
    model: str
    answers: dict[str, Any]
    usage: dict[str, Any] = field(default_factory=dict)
    latency_ms: int = 0
    request_id: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


Transport = Callable[[str, bytes, dict[str, str], float], tuple[int, bytes]]


def _default_transport(
    url: str, body: bytes, headers: dict[str, str], timeout: float
) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(resp.status), resp.read()
    except urllib.error.HTTPError as exc:
        payload = exc.read() if hasattr(exc, "read") else b""
        return int(exc.code), payload
    except urllib.error.URLError as exc:
        raise JevClientError(f"Jev unreachable at {url}") from exc


def _serialize_state(state: Any) -> str:
    if isinstance(state, str):
        return state
    return json.dumps(state, ensure_ascii=False)


class JevClient:
    """Thin decisions client. API key is read from the env name in config only."""

    def __init__(
        self,
        config: JevConfig | None = None,
        *,
        transport: Transport | None = None,
    ) -> None:
        self._config = config or JevConfig()
        self._transport = transport or _default_transport

    @property
    def config(self) -> JevConfig:
        return self._config

    def api_key_present(self) -> bool:
        return bool((os.environ.get(self._config.api_key_env) or "").strip())

    def decide(
        self,
        *,
        state: Any,
        questions: dict[str, Any],
        model: str | None = None,
    ) -> JevDecisionResult:
        if not isinstance(questions, dict) or not questions:
            raise JevClientError("questions must be a non-empty object keyed by name")
        api_key = (os.environ.get(self._config.api_key_env) or "").strip()
        if not api_key:
            raise JevClientError(
                f"{self._config.api_key_env} is not set; configure via environment only"
            )

        payload = {
            "model": model or self._config.model,
            "state": _serialize_state(state),
            "questions": questions,
        }
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {api_key}",
        }
        url = self._config.decisions_url
        started = time.perf_counter()
        # Selectel SSL from some cloud egress is flaky; retry transient failures.
        last_err: Exception | None = None
        status = 0
        raw_bytes = b""
        for attempt in range(1, 6):
            try:
                status, raw_bytes = self._transport(
                    url, body, headers, float(self._config.timeout_seconds)
                )
                last_err = None
                break
            except JevClientError as exc:
                last_err = exc
                if attempt >= 5:
                    break
                time.sleep(float(attempt))
        if last_err is not None:
            raise last_err
        latency_ms = int((time.perf_counter() - started) * 1000)
        text = raw_bytes.decode("utf-8", errors="replace")
        try:
            parsed = json.loads(text) if text else {}
        except json.JSONDecodeError as exc:
            raise JevClientError(
                f"Jev HTTP {status}: non-JSON body ({len(text)} bytes)"
            ) from exc
        if status >= 400:
            err = parsed.get("error") if isinstance(parsed, dict) else None
            code = ""
            msg = ""
            if isinstance(err, dict):
                code = str(err.get("code") or "")
                msg = str(err.get("message") or "")
            raise JevClientError(
                f"Jev HTTP {status}"
                + (f" code={code}" if code else "")
                + (f" message={msg}" if msg else "")
            )
        if not isinstance(parsed, dict):
            raise JevClientError("unexpected Jev response shape")
        answers = parsed.get("answers")
        if not isinstance(answers, dict):
            raise JevClientError("Jev response missing answers object")
        usage = parsed.get("usage") if isinstance(parsed.get("usage"), dict) else {}
        return JevDecisionResult(
            model=str(parsed.get("model") or model or self._config.model),
            answers=answers,
            usage=dict(usage),
            latency_ms=latency_ms,
            request_id=str(parsed.get("id")) if parsed.get("id") else None,
            raw=parsed,
        )
