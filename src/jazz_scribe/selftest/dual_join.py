"""Dual-join harness wrapper (createRoom + two contexts). Live needs JAZZ_SDK_KEY."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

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
    if app_home is not None:
        return app_home / "bridge"
    # src/jazz_scribe/selftest/dual_join.py → repo/bridge
    return Path(__file__).resolve().parents[3] / "bridge"


def dual_join_script(bridge: Path) -> Path:
    return bridge / "scripts" / "run_selftest_dual_join.mjs"


def parse_dual_join_stdout(stdout: str) -> dict[str, Any]:
    text = stdout.strip()
    if not text:
        return {"ok": False, "fatal": "empty dual-join stdout"}
    # Last JSON object in output.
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


def run_dual_join(
    *,
    app_home: Path | None = None,
    env: dict[str, str] | None = None,
    timeout_s: float = 180.0,
) -> DualJoinResult:
    """
    Run Node dual-join harness.

    Exit codes from Node: 0 ok, 1 fail, 2 missing secrets.
    """
    bridge = bridge_root(app_home)
    script = dual_join_script(bridge)
    if not script.is_file():
        return DualJoinResult(
            ok=False,
            roster_names=[],
            room_created=False,
            raw={"ok": False, "fatal": f"missing script {script}"},
            exit_code=2,
        )
    if not (os.environ.get("JAZZ_SDK_KEY") or (env or {}).get("JAZZ_SDK_KEY")):
        return DualJoinResult(
            ok=False,
            roster_names=[],
            room_created=False,
            raw={
                "ok": False,
                "missing": ["JAZZ_SDK_KEY"],
                "note": "Set env/Cursor Secrets; do not paste in chat.",
            },
            exit_code=2,
        )

    node = shutil.which("node") or "node"
    merged = dict(os.environ)
    if env:
        merged.update(env)
    # Never require customer UI room — createRoom by default.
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
        exit_code=0 if ok else (proc.returncode or 1),
    )
