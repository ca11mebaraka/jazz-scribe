"""Shared HTTP helpers for LLM providers (retries, safe logging)."""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from typing import Any

log = logging.getLogger("jazz_scribe.llm.http")


def post_json(
    url: str,
    body: dict[str, Any],
    *,
    headers: dict[str, str] | None = None,
    timeout_seconds: float = 60.0,
    retries: int = 2,
    backoff_seconds: float = 0.4,
    provider: str = "llm",
    model: str = "",
) -> dict[str, Any]:
    """POST JSON with retries. Logs status/bytes/latency — never request/response text."""
    data = json.dumps(body).encode("utf-8")
    hdrs = {"Content-Type": "application/json", "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    attempts = max(1, retries + 1)
    last_exc: Exception | None = None
    for attempt in range(attempts):
        started = time.perf_counter()
        req = urllib.request.Request(url, data=data, headers=hdrs, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                raw = resp.read()
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                log.info(
                    "llm_http ok provider=%s model=%s status=%s bytes=%s elapsed_ms=%s attempt=%s",
                    provider,
                    model or "-",
                    getattr(resp, "status", 200),
                    len(raw),
                    elapsed_ms,
                    attempt + 1,
                )
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            log.warning(
                "llm_http http_error provider=%s model=%s status=%s elapsed_ms=%s attempt=%s",
                provider,
                model or "-",
                exc.code,
                elapsed_ms,
                attempt + 1,
            )
            last_exc = RuntimeError(f"LLM HTTP {exc.code} from {url}")
            # Retry 408/429/5xx only.
            if exc.code not in {408, 429, 500, 502, 503, 504} or attempt + 1 >= attempts:
                raise last_exc from exc
        except urllib.error.URLError as exc:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            log.warning(
                "llm_http unreachable provider=%s model=%s elapsed_ms=%s attempt=%s",
                provider,
                model or "-",
                elapsed_ms,
                attempt + 1,
            )
            last_exc = RuntimeError(f"LLM unreachable at {url}")
            if attempt + 1 >= attempts:
                raise last_exc from exc
        except TimeoutError as exc:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            log.warning(
                "llm_http timeout provider=%s model=%s elapsed_ms=%s attempt=%s",
                provider,
                model or "-",
                elapsed_ms,
                attempt + 1,
            )
            last_exc = RuntimeError(f"LLM timeout at {url}")
            if attempt + 1 >= attempts:
                raise last_exc from exc
        time.sleep(backoff_seconds * (attempt + 1))
    assert last_exc is not None
    raise last_exc
