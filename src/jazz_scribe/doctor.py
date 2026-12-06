"""``jazz-scribe doctor`` — operator health check (extends self-check).

Never prints secret values; only set/missing. Supports ``--json`` for CI/scripts.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from jazz_scribe import __version__
from jazz_scribe.asr_deps import faster_whisper_status, gigaam_status
from jazz_scribe.disk_util import disk_status, ensure_disk_space
from jazz_scribe.self_check import SelfCheckResult, resolve_app_home, run_self_check

# Env keys that matter for live/bridge; values never appear in output.
_SECRET_KEYS = (
    "JAZZ_SDK_KEY",
    "JAZZ_SDK_KEY_FILE",
    "JAZZ_ROOM_ID",
    "JAZZ_ROOM_URL",
    "JAZZ_ROOM_PASSWORD",
    "JAZZ_CONFERENCE_ID",
    "HF_TOKEN",
    "HF_API_KEY",
    "GIGACHAT_CREDENTIALS",
    "GIGACHAT_CLIENT_ID",
    "GIGACHAT_CLIENT_SECRET",
)


@dataclass(slots=True)
class DoctorCheck:
    id: str
    status: str  # ok | warn | fail | info
    message: str
    hint: str = ""


@dataclass(slots=True)
class DoctorReport:
    ok: bool
    version: str
    app_home: str
    checks: list[DoctorCheck] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "version": self.version,
            "app_home": self.app_home,
            "checks": [asdict(c) for c in self.checks],
        }


def _secret_present(key: str) -> bool:
    if key.endswith("_FILE"):
        path = (os.environ.get(key) or "").strip()
        return bool(path) and Path(path).is_file()
    return bool((os.environ.get(key) or "").strip())


def _probe_network(*, timeout_s: float = 1.5) -> tuple[str, str]:
    """Best-effort DNS/TCP probe; never requires live Jazz credentials."""
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=timeout_s).close()
        return "ok", "сеть: TCP 1.1.1.1:53 доступен (egress ok)"
    except OSError as exc:
        return "warn", f"сеть: egress недоступен или ограничен ({exc})"


def run_doctor(
    *,
    app_home: Path | None = None,
    network: bool = True,
    min_free_mb: float = 512.0,
) -> DoctorReport:
    home = resolve_app_home(app_home)
    report = DoctorReport(ok=True, version=__version__, app_home=str(home))
    checks: list[DoctorCheck] = []

    checks.append(
        DoctorCheck(
            id="version",
            status="ok",
            message=f"jazz-scribe {__version__}",
        )
    )

    # Reuse portable self-check core (ASR extras, bridge, writability, Windows probes).
    base: SelfCheckResult = run_self_check(app_home=home)
    for item in base.checks:
        checks.append(DoctorCheck(id="self_check", status="ok", message=item))
    for item in base.warnings:
        checks.append(DoctorCheck(id="self_check", status="warn", message=item))
    for item in base.failures:
        checks.append(
            DoctorCheck(
                id="self_check",
                status="fail",
                message=item,
                hint="См. docs/runbook/troubleshooting-ru.md и portable-windows.md",
            )
        )

    # Extras (explicit rows even when self-check already mentioned them).
    fw_ok, fw_info = faster_whisper_status()
    checks.append(
        DoctorCheck(
            id="extra_whisper",
            status="ok" if fw_ok else "warn",
            message=(
                f"extra asr-whisper: faster_whisper={fw_info}"
                if fw_ok
                else f"extra asr-whisper: отсутствует ({fw_info})"
            ),
            hint=""
            if fw_ok
            else 'pip install "jazz-scribe[asr-whisper]" или fetch-models / portable zip',
        )
    )
    ga_ok, ga_info = gigaam_status()
    checks.append(
        DoctorCheck(
            id="extra_gigaam",
            status="ok" if ga_ok else "warn",
            message=(
                f"extra asr-gigaam: gigaam={ga_info}"
                if ga_ok
                else f"extra asr-gigaam: отсутствует ({ga_info})"
            ),
            hint=""
            if ga_ok
            else 'pip install "jazz-scribe[asr-gigaam]" (torch CPU + gigaam) для RU auto',
        )
    )

    # Models on disk
    models = home / "models"
    if models.is_dir():
        packs = [p for p in models.iterdir() if p.is_dir()]
        size = sum(f.stat().st_size for f in models.rglob("*") if f.is_file())
        checks.append(
            DoctorCheck(
                id="models_disk",
                status="ok" if packs or (models / "manifest.json").is_file() else "warn",
                message=(
                    f"models/: {len(packs)} pack dir(s), ~{size / (1024**2):.1f} MiB on disk"
                ),
                hint=""
                if packs
                else "jazz-scribe fetch-models --profile balanced",
            )
        )
    else:
        checks.append(
            DoctorCheck(
                id="models_disk",
                status="warn",
                message="models/ отсутствует",
                hint="jazz-scribe fetch-models --profile balanced",
            )
        )

    # Disk free space
    try:
        status = disk_status(home / "meetings")
        low = ensure_disk_space(home / "meetings", min_free_mb=min_free_mb)
        if low is None:
            checks.append(
                DoctorCheck(
                    id="disk",
                    status="ok",
                    message=f"диск: ~{status.free_mb:.0f} МБ свободно (≥{min_free_mb:.0f})",
                )
            )
        else:
            checks.append(
                DoctorCheck(
                    id="disk",
                    status="fail",
                    message=f"диск: мало места (~{status.free_mb:.0f} МБ)",
                    hint="jazz-scribe meetings purge --older-than-days 14 --yes",
                )
            )
    except OSError as exc:
        checks.append(
            DoctorCheck(
                id="disk",
                status="warn",
                message=f"диск: не удалось проверить ({exc})",
            )
        )

    # ffmpeg (optional for TTS resample / some selftest paths)
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        checks.append(
            DoctorCheck(id="ffmpeg", status="ok", message=f"ffmpeg: {ffmpeg}")
        )
    else:
        checks.append(
            DoctorCheck(
                id="ffmpeg",
                status="warn",
                message="ffmpeg не найден в PATH",
                hint="Опционален: TTS resample / Opus-like audio_path. "
                "Live ASR (GigaAM/Whisper) и offline selftest fixture/silence "
                "работают без ffmpeg/sox. Установите только если нужен TTS.",
            )
        )

    # Microphone — we cannot open devices portably in CI; report guidance.
    checks.append(
        DoctorCheck(
            id="microphone",
            status="info",
            message="микрофон: не зондируется автоматически (OS/браузерный capture)",
            hint="Для live проверьте права ОС на микрофон и bridge --headed smoke. "
            "CI использует --mock без устройства.",
        )
    )

    # Secrets: set/missing only
    present = [k for k in _SECRET_KEYS if _secret_present(k)]
    missing_core = [
        k
        for k in ("JAZZ_SDK_KEY", "JAZZ_SDK_KEY_FILE")
        if not _secret_present(k)
    ]
    room_ok = any(
        _secret_present(k) for k in ("JAZZ_ROOM_ID", "JAZZ_ROOM_URL", "JAZZ_CONFERENCE_ID")
    )
    checks.append(
        DoctorCheck(
            id="secrets",
            status="ok" if present else "warn",
            message=(
                f"секреты: заданы {len(present)} ключ(ей) "
                f"[{', '.join(present) if present else 'нет'}] (значения скрыты)"
            ),
            hint=""
            if present
            else "Заполните .env (JAZZ_SDK_KEY, JAZZ_ROOM_*) — значения не логируются",
        )
    )
    if missing_core and not _secret_present("JAZZ_SDK_KEY") and not _secret_present(
        "JAZZ_SDK_KEY_FILE"
    ):
        checks.append(
            DoctorCheck(
                id="secrets_sdk",
                status="warn",
                message="JAZZ_SDK_KEY не задан — live/selftest-dual-join недоступны",
                hint="Добавьте JAZZ_SDK_KEY в .env или используйте live --mock",
            )
        )
    if not room_ok:
        checks.append(
            DoctorCheck(
                id="secrets_room",
                status="warn",
                message="комната: нет JAZZ_ROOM_ID/URL — live без --mock не стартует",
                hint="Задайте JAZZ_ROOM_URL или JAZZ_ROOM_ID (+ пароль)",
            )
        )

    if network:
        st, msg = _probe_network()
        checks.append(
            DoctorCheck(
                id="network",
                status=st,
                message=msg,
                hint=""
                if st == "ok"
                else "Проверьте firewall/прокси; offline mock/simulate не требуют сеть",
            )
        )
    else:
        checks.append(
            DoctorCheck(
                id="network",
                status="info",
                message="сеть: проверка отключена (--no-network)",
            )
        )

    report.checks = checks
    report.ok = not any(c.status == "fail" for c in checks)
    return report


def format_doctor_text(report: DoctorReport) -> str:
    lines = [f"jazz-scribe doctor {report.version}", f"app_home={report.app_home}", ""]
    for c in report.checks:
        tag = {"ok": "OK  ", "warn": "WARN", "fail": "FAIL", "info": "INFO"}.get(
            c.status, c.status.upper()[:4]
        )
        lines.append(f"  {tag} [{c.id}] {c.message}")
        if c.hint:
            lines.append(f"       → {c.hint}")
    lines.append("")
    lines.append("PASS" if report.ok else "FAIL")
    return "\n".join(lines)


def format_doctor_json(report: DoctorReport) -> str:
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n"
