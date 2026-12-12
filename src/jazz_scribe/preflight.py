"""``jazz-scribe preflight`` — checks before joining a live room.

Never prints secret values. Exit: 0 when no ``fail`` checks; non-zero otherwise.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from jazz_scribe import __version__
from jazz_scribe.asr.config import GIGAAM_DISK_MB, MODEL_RAM_MB, AsrConfig, resolve_model
from jazz_scribe.asr.memory import available_ram_mb
from jazz_scribe.cpuinfo import physical_cpu_count
from jazz_scribe.disk_util import disk_status
from jazz_scribe.self_check import resolve_app_home

# PCM16 mono @ 16 kHz → bytes/second (WAV payload, ignoring 44-byte header).
_WAV_BYTES_PER_SEC = 16_000 * 2
_DEFAULT_HOST = "salutejazz.ru"
_RTF_WARN = 0.7
# Minimum physical cores for comfortable live (GigaAM + Chromium bridge).
_MIN_CORES_WARN = 2
_MIN_CORES_FAIL = 1


@dataclass(slots=True)
class PreflightCheck:
    id: str
    status: str  # ok | warn | fail | info | skip
    message: str
    hint: str = ""
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class PreflightReport:
    ok: bool
    version: str
    app_home: str
    checks: list[PreflightCheck] = field(default_factory=list)
    rtf: float | None = None
    hours_wav_estimate: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "version": self.version,
            "app_home": self.app_home,
            "rtf": self.rtf,
            "hours_wav_estimate": self.hours_wav_estimate,
            "checks": [asdict(c) for c in self.checks],
        }


def _env_present(key: str) -> bool:
    if key.endswith("_FILE"):
        path = (os.environ.get(key) or "").strip()
        return bool(path) and Path(path).is_file()
    return bool((os.environ.get(key) or "").strip())


def _host_from_url(url: str | None) -> str:
    raw = (url or "").strip() or os.environ.get("JAZZ_SERVER_URL", "").strip()
    if not raw:
        room = os.environ.get("JAZZ_ROOM_URL", "").strip()
        raw = room
    if not raw:
        return _DEFAULT_HOST
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urlparse(raw)
    return parsed.hostname or _DEFAULT_HOST


def estimate_wav_hours(free_bytes: int, *, tracks: int = 1) -> float:
    """Hours of mono PCM16/16k WAV that fit in ``free_bytes`` (× tracks)."""
    rate = _WAV_BYTES_PER_SEC * max(1, int(tracks))
    if free_bytes <= 0 or rate <= 0:
        return 0.0
    return free_bytes / rate / 3600.0


def _check_versions(home: Path) -> list[PreflightCheck]:
    out = [
        PreflightCheck(
            id="version",
            status="ok",
            message=f"jazz-scribe {__version__} (Python {sys.version.split()[0]})",
            detail={"python": sys.version.split()[0], "app": __version__},
        )
    ]
    node = shutil.which("node")
    if node:
        try:
            proc = subprocess.run(
                [node, "--version"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            ver = (proc.stdout or proc.stderr or "").strip() or "unknown"
            out.append(
                PreflightCheck(
                    id="node",
                    status="ok",
                    message=f"Node.js {ver} ({node})",
                    detail={"path": node, "version": ver},
                )
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            out.append(
                PreflightCheck(
                    id="node",
                    status="warn",
                    message=f"Node найден, но --version не удался: {exc}",
                    hint="Переустановите Node LTS и проверьте PATH",
                )
            )
    else:
        # Portable may ship runtime/node
        portable = home / "runtime" / "node" / ("node.exe" if os.name == "nt" else "node")
        if portable.is_file():
            out.append(
                PreflightCheck(
                    id="node",
                    status="ok",
                    message=f"Node (portable): {portable}",
                    detail={"path": str(portable)},
                )
            )
        else:
            out.append(
                PreflightCheck(
                    id="node",
                    status="fail",
                    message="Node.js не найден в PATH",
                    hint="Установите Node LTS или используйте portable zip с runtime/node",
                )
            )
    return out


def _check_bridge(home: Path) -> list[PreflightCheck]:
    out: list[PreflightCheck] = []
    bridge = home / "bridge"
    pkg = bridge / "package.json"
    if not pkg.is_file():
        # Source checkout: bridge next to package root
        alt = Path(__file__).resolve().parents[2] / "bridge" / "package.json"
        if alt.is_file():
            bridge = alt.parent
            pkg = alt
    if pkg.is_file():
        out.append(
            PreflightCheck(
                id="bridge_package",
                status="ok",
                message=f"bridge/package.json: {pkg}",
            )
        )
    else:
        out.append(
            PreflightCheck(
                id="bridge_package",
                status="fail",
                message="bridge/package.json не найден",
                hint="Запускайте из app-home portable или корня репозитория",
            )
        )
        return out

    modules = bridge / "node_modules"
    if modules.is_dir():
        out.append(
            PreflightCheck(
                id="bridge_deps",
                status="ok",
                message="bridge/node_modules присутствует",
            )
        )
    else:
        out.append(
            PreflightCheck(
                id="bridge_deps",
                status="warn",
                message="bridge/node_modules отсутствует",
                hint="cd bridge && npm ci  (или npm install)",
            )
        )

    bundle = bridge / "browser" / "join_host.bundle.js"
    if bundle.is_file():
        out.append(
            PreflightCheck(
                id="bridge_bundle",
                status="ok",
                message="join_host.bundle.js собран",
            )
        )
    else:
        out.append(
            PreflightCheck(
                id="bridge_bundle",
                status="warn",
                message="join_host.bundle.js нет — live соберёт при старте",
                hint="cd bridge && npm run build:browser",
            )
        )
    return out


def _check_disk(
    meetings: Path, *, hours_target: float = 3.0
) -> tuple[list[PreflightCheck], float | None]:
    out: list[PreflightCheck] = []
    hours: float | None = None
    try:
        meetings.mkdir(parents=True, exist_ok=True)
        st = disk_status(meetings)
        hours = estimate_wav_hours(st.free_bytes, tracks=1)
        status = "ok"
        if hours < 1.0:
            status = "fail"
        elif hours < hours_target:
            status = "warn"
        out.append(
            PreflightCheck(
                id="disk",
                status=status,
                message=(
                    f"диск: ~{st.free_gb:.1f} ГиБ свободно ≈ {hours:.1f} ч mono WAV "
                    f"16 кГц (цель ≥{hours_target:.0f} ч)"
                ),
                hint=""
                if status == "ok"
                else "jazz-scribe meetings purge --older-than-days 14 --yes; освободите диск",
                detail={
                    "free_bytes": st.free_bytes,
                    "hours_mono_wav_16k": round(hours, 2),
                    "bytes_per_sec": _WAV_BYTES_PER_SEC,
                },
            )
        )
    except OSError as exc:
        out.append(
            PreflightCheck(
                id="disk",
                status="fail",
                message=f"диск: ошибка проверки ({exc})",
                hint="Проверьте путь meetings и права записи",
            )
        )
    return out, hours


def _check_meetings_perms(meetings: Path) -> list[PreflightCheck]:
    out: list[PreflightCheck] = []
    try:
        meetings.mkdir(parents=True, exist_ok=True)
        from jazz_scribe.fs_security import restrict_dir

        restrict_dir(meetings)
        marker = meetings / ".preflight_write"
        marker.write_text("ok", encoding="utf-8")
        marker.unlink(missing_ok=True)
        mode_hint = ""
        if os.name != "nt":
            mode = meetings.stat().st_mode & 0o777
            mode_hint = f", mode={oct(mode)}"
            if mode != 0o700:
                out.append(
                    PreflightCheck(
                        id="meetings_perms",
                        status="warn",
                        message=f"meetings доступен для записи{mode_hint} (ожидается 0700)",
                        hint="chmod 700 на каталог meetings",
                    )
                )
                return out
        out.append(
            PreflightCheck(
                id="meetings_perms",
                status="ok",
                message=f"meetings: запись OK{mode_hint}",
            )
        )
    except OSError as exc:
        out.append(
            PreflightCheck(
                id="meetings_perms",
                status="fail",
                message=f"meetings: нет записи ({exc})",
                hint="Выберите каталог пользователя (не Program Files)",
            )
        )
    return out


def _check_cpu() -> list[PreflightCheck]:
    """Physical cores for ASR thread default + Chromium bridge headroom."""
    cores = physical_cpu_count()
    logical = os.cpu_count() or cores
    if cores < _MIN_CORES_FAIL:
        status = "fail"
        hint = "Live ASR на 1 ядре нереален; используйте record-only / более мощный ПК"
    elif cores < _MIN_CORES_WARN:
        status = "warn"
        hint = (
            "Рекомендуется ≥2 физ. ядра (лучше 4). "
            "См. docs/runbook/weak-machine-ru.md; --asr-profile fast; JAZZ_ASR_CPU_THREADS=1"
        )
    elif cores < 4:
        status = "warn"
        hint = (
            "На 2 ядрах оставьте ASR на 1–2 потоках (JAZZ_ASR_CPU_THREADS); "
            "Chromium bridge конкурирует за CPU. docs/runbook/weak-machine-ru.md"
        )
    else:
        status = "ok"
        hint = ""
    return [
        PreflightCheck(
            id="cpu",
            status=status,
            message=f"CPU: ~{cores} физ. ядер (logical={logical})",
            hint=hint,
            detail={"physical_cores": cores, "logical_cpus": logical},
        )
    ]


def _check_ram(asr: AsrConfig) -> list[PreflightCheck]:
    out: list[PreflightCheck] = []
    avail = available_ram_mb()
    engine = (asr.engine or "auto").lower()
    model = resolve_model(asr) if engine != "none" else None
    need: int | None = None
    if engine in {"gigaam", "auto"}:
        # GigaAM ~1.8–2.0 GiB RSS measured; keep 2200 + browser headroom messaging.
        need = 2200
        label = f"GigaAM (~{need} МиБ RSS)"
    elif engine in {"faster_whisper", "language_router", "mixed"}:
        mid = str(model or "medium")
        need = MODEL_RAM_MB.get(mid, 4600)
        label = f"Whisper {mid} (~{need} МиБ)"
    elif engine == "mock":
        need = 200
        label = "mock ASR"
    else:
        need = 500
        label = engine

    if avail is None:
        out.append(
            PreflightCheck(
                id="ram",
                status="warn",
                message=f"RAM: не удалось измерить (нужно ~{need} МиБ для {label})",
                hint="Задайте JAZZ_AVAILABLE_RAM_MB или закройте тяжёлые приложения",
                detail={"need_mb": need},
            )
        )
        return out
    status = "ok" if avail >= need + 400 else ("warn" if avail >= need else "fail")
    out.append(
        PreflightCheck(
            id="ram",
            status=status,
            message=f"RAM: доступно ~{avail} МиБ, нужно ~{need} МиБ ({label})",
            hint=""
            if status == "ok"
            else (
                "--asr-profile fast / --asr-low-memory или закрыть браузеры; "
                "минимум ~4 ГиБ свободной RAM под GigaAM+bridge "
                "(docs/runbook/weak-machine-ru.md)"
            ),
            detail={"available_mb": avail, "need_mb": need, "model": model},
        )
    )
    return out


def _check_models(home: Path, asr: AsrConfig) -> list[PreflightCheck]:
    out: list[PreflightCheck] = []
    models = home / "models"
    engine = (asr.engine or "auto").lower()
    if engine in {"mock", "none"}:
        out.append(
            PreflightCheck(
                id="models",
                status="ok",
                message=f"модели: не требуются для --asr {engine}",
            )
        )
        return out
    if not models.is_dir():
        out.append(
            PreflightCheck(
                id="models",
                status="warn",
                message="models/ нет — первый live скачает веса",
                hint="jazz-scribe fetch-models --profile balanced",
            )
        )
        return out
    packs = [p.name for p in models.iterdir() if p.is_dir()]
    size = sum(f.stat().st_size for f in models.rglob("*") if f.is_file())
    # GigaAM pack size hint
    giga_hint = ""
    if engine in {"gigaam", "auto"}:
        giga_hint = f"; GigaAM disk≈{GIGAAM_DISK_MB.get('v2_rnnt', 450)} МиБ"
    status = "ok" if packs or (models / "manifest.json").is_file() else "warn"
    out.append(
        PreflightCheck(
            id="models",
            status=status,
            message=(
                f"models/: {len(packs)} pack(s), ~{size / (1024**2):.0f} МиБ{giga_hint}"
            ),
            hint="" if status == "ok" else "jazz-scribe fetch-models --profile balanced",
            detail={"packs": packs[:12], "bytes": size},
        )
    )
    return out


def _check_secrets(*, mock: bool = False) -> list[PreflightCheck]:
    out: list[PreflightCheck] = []
    sdk = _env_present("JAZZ_SDK_KEY") or _env_present("JAZZ_SDK_KEY_FILE")
    room = any(
        _env_present(k)
        for k in ("JAZZ_ROOM_ID", "JAZZ_ROOM_URL", "JAZZ_CONFERENCE_ID")
    )
    password = _env_present("JAZZ_ROOM_PASSWORD") or (
        "psw=" in (os.environ.get("JAZZ_ROOM_URL") or "").lower()
    )
    out.append(
        PreflightCheck(
            id="env_sdk",
            status="ok" if sdk else ("warn" if mock else "fail"),
            message=(
                "JAZZ_SDK_KEY: задан"
                if sdk
                else (
                    "JAZZ_SDK_KEY: отсутствует (для --mock не нужен)"
                    if mock
                    else "JAZZ_SDK_KEY: отсутствует"
                )
            ),
            hint=""
            if sdk or mock
            else (
                "Добавьте JAZZ_SDK_KEY в .env рядом с jazz-scribe.cmd "
                "(или JAZZ_SDK_KEY_FILE). Значение не логируется. "
                "Без ключа: live --mock. См. docs/live-operator-runbook-ru.md"
            ),
            detail={"present": sdk, "mock": mock},
        )
    )
    out.append(
        PreflightCheck(
            id="env_room",
            status="ok" if room else "warn",
            message="комната (ID/URL): задана" if room else "комната (ID/URL): не задана",
            hint=""
            if room
            else "Задайте JAZZ_ROOM_URL или JAZZ_ROOM_ID до live (WARN не блокирует --mock)",
            detail={"present": room},
        )
    )
    out.append(
        PreflightCheck(
            id="env_password",
            status="ok" if password else "warn",
            message=(
                "пароль комнаты: переменная/psw в URL присутствует"
                if password
                else "пароль комнаты: не обнаружен"
            ),
            hint=""
            if password
            else (
                "JAZZ_ROOM_PASSWORD или psw= в JAZZ_ROOM_URL "
                "(значение скрыто в логах/doctor)"
            ),
            detail={"present": password},
        )
    )
    return out


def probe_salutejazz_host(
    host: str,
    *,
    timeout_s: float = 3.0,
) -> PreflightCheck:
    """DNS + TLS handshake only — never sends Jazz credentials."""
    detail: dict[str, Any] = {"host": host}
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        detail["addrs"] = sorted({i[4][0] for i in infos})[:4]
    except OSError as exc:
        return PreflightCheck(
            id="salutejazz_dns",
            status="fail",
            message=f"DNS {host}: ошибка ({exc})",
            hint="Проверьте сеть/VPN/DNS; для --mock не требуется",
            detail=detail,
        )
    try:
        raw = socket.create_connection((host, 443), timeout=timeout_s)
        try:
            ctx = ssl.create_default_context()
            with ctx.wrap_socket(raw, server_hostname=host) as tls:
                detail["tls_version"] = tls.version()
                cert = tls.getpeercert()
                detail["cert_subject"] = str(cert.get("subject") if cert else "")[:120]
        finally:
            try:
                raw.close()
            except OSError:
                pass
        return PreflightCheck(
            id="salutejazz_tls",
            status="ok",
            message=f"SaluteJazz {host}: DNS+TLS OK (секреты не отправлялись)",
            detail=detail,
        )
    except OSError as exc:
        return PreflightCheck(
            id="salutejazz_tls",
            status="fail",
            message=f"TLS {host}:443 недоступен ({exc})",
            hint="Firewall/прокси; корпоративный MITM — установите корневые сертификаты",
            detail=detail,
        )


def _check_windows_power() -> list[PreflightCheck]:
    if os.name != "nt" and sys.platform != "win32":
        return [
            PreflightCheck(
                id="power",
                status="skip",
                message="режим питания: не Windows — пропуск",
            )
        ]
    out: list[PreflightCheck] = []
    # Best-effort: powercfg /a lists available sleep states; query scheme is heavy.
    powercfg = shutil.which("powercfg")
    if not powercfg:
        out.append(
            PreflightCheck(
                id="power",
                status="warn",
                message="Windows: powercfg не найден — проверьте сон вручную",
                hint="Параметры → Система → Питание: отключите сон на время встречи",
            )
        )
        return out
    try:
        proc = subprocess.run(
            [powercfg, "/query", "SCHEME_CURRENT", "SUB_SLEEP", "STANDBYIDLE"],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        text = (proc.stdout or "") + (proc.stderr or "")
        # AC/DC index values; 0x00000000 = never
        if "0x00000000" in text and text.lower().count("0x00000000") >= 1:
            out.append(
                PreflightCheck(
                    id="power",
                    status="ok",
                    message="Windows сон (StandbyIdle): похоже отключён или 0 в схеме",
                    detail={"raw_tail": text[-200:]},
                )
            )
        else:
            out.append(
                PreflightCheck(
                    id="power",
                    status="warn",
                    message="Windows: возможен переход в сон во время записи",
                    hint="powercfg /change standby-timeout-ac 0  и для DC; "
                    "или Параметры → Питание → Никогда",
                    detail={"raw_tail": text[-200:]},
                )
            )
    except (OSError, subprocess.TimeoutExpired) as exc:
        out.append(
            PreflightCheck(
                id="power",
                status="warn",
                message=f"Windows питание: не удалось опросить ({exc})",
                hint="Отключите сон вручную на время длинной встречи",
            )
        )
    return out


def run_asr_self_probe(
    asr_config: AsrConfig,
    *,
    seconds: float = 3.0,
    rtf_warn: float = _RTF_WARN,
) -> tuple[PreflightCheck, float | None]:
    """Run ``seconds`` of synthetic PCM through the selected engine; return RTF."""
    from jazz_scribe.asr.factory import build_asr_engine
    from jazz_scribe.audio_path import tone_pcm
    from jazz_scribe.segmenter import AudioSegment

    engine_name = (asr_config.engine or "mock").lower()
    if engine_name in {"none", "record", "record_only"}:
        return (
            PreflightCheck(
                id="asr_probe",
                status="skip",
                message="ASR probe: пропуск (--asr none / record-only)",
            ),
            None,
        )
    try:
        engine = build_asr_engine(asr_config)
    except Exception as exc:  # noqa: BLE001
        return (
            PreflightCheck(
                id="asr_probe",
                status="fail",
                message=f"ASR probe: не удалось создать движок ({exc})",
                hint="pip install jazz-scribe[asr] / fetch-models; или --asr mock",
            ),
            None,
        )

    pcm = tone_pcm(16_000, seconds, freq=220.0, amp=0.2)
    # Mix a second partial tone so energy VAD passes.
    pcm2 = tone_pcm(16_000, seconds, freq=440.0, amp=0.15)
    mixed = bytearray()
    for i in range(0, min(len(pcm), len(pcm2)), 2):
        a = int.from_bytes(pcm[i : i + 2], "little", signed=True)
        b = int.from_bytes(pcm2[i : i + 2], "little", signed=True)
        mixed.extend(max(-32768, min(32767, (a + b) // 2)).to_bytes(2, "little", signed=True))
    segment = AudioSegment("preflight", 0, 1, 16_000, bytes(mixed))
    t0 = time.perf_counter()
    try:
        _text = engine.transcribe(segment)
    except Exception as exc:  # noqa: BLE001
        return (
            PreflightCheck(
                id="asr_probe",
                status="fail",
                message=f"ASR probe: ошибка transcribe ({type(exc).__name__}: {exc})",
                hint="Смените --asr-profile fast или проверьте модели",
            ),
            None,
        )
    elapsed = time.perf_counter() - t0
    rtf = elapsed / max(seconds, 1e-6)
    status = "ok"
    hint = ""
    if rtf > rtf_warn:
        status = "warn"
        hint = (
            f"RTF={rtf:.2f} > {rtf_warn}: на длинной встрече возможен лаг. "
            "При 3+ говорящих эффективная нагрузка ≈ RTF×N — очередь упрётся в "
            "lag≥8 с (downgrade профиля) и overflow→deferred. "
            "Рекомендации: --asr-profile fast, JAZZ_ASR_CPU_THREADS, "
            "--asr-low-memory, JAZZ_AUTO_DEFER_ASR=1; "
            "docs/runbook/weak-machine-ru.md."
        )
    return (
        PreflightCheck(
            id="asr_probe",
            status=status,
            message=(
                f"ASR probe: {seconds:.0f} с синтетики → RTF={rtf:.2f} "
                f"(engine={getattr(engine, 'name', engine_name)}/"
                f"{getattr(engine, 'model', '?')})"
            ),
            hint=hint,
            detail={
                "rtf": round(rtf, 3),
                "elapsed_s": round(elapsed, 3),
                "audio_s": seconds,
                "engine": getattr(engine, "name", engine_name),
                "model": getattr(engine, "model", None),
            },
        ),
        rtf,
    )


def run_preflight(
    *,
    app_home: Path | None = None,
    url: str | None = None,
    asr: AsrConfig | None = None,
    network: bool = True,
    probe_asr: bool = True,
    hours_target: float = 3.0,
    lightweight: bool = False,
    mock: bool = False,
) -> PreflightReport:
    """Full or lightweight preflight. ``lightweight`` skips ASR probe + power query.

    ``mock`` mirrors ``live --mock``: missing JAZZ_SDK_KEY is WARN, not FAIL.
    """
    home = resolve_app_home(app_home)
    asr_cfg = asr or AsrConfig(engine="auto", profile="balanced")
    report = PreflightReport(ok=True, version=__version__, app_home=str(home))
    checks: list[PreflightCheck] = []

    checks.extend(_check_versions(home))
    checks.extend(_check_bridge(home))
    disk_checks, hours = _check_disk(home / "meetings", hours_target=hours_target)
    checks.extend(disk_checks)
    report.hours_wav_estimate = hours
    checks.extend(_check_meetings_perms(home / "meetings"))
    checks.extend(_check_cpu())
    checks.extend(_check_ram(asr_cfg))
    checks.extend(_check_models(home, asr_cfg))
    checks.extend(_check_secrets(mock=mock))

    if network:
        host = _host_from_url(url)
        checks.append(probe_salutejazz_host(host))
    else:
        checks.append(
            PreflightCheck(
                id="salutejazz_tls",
                status="skip",
                message="SaluteJazz TLS: пропуск (--no-network)",
            )
        )

    if not lightweight:
        checks.extend(_check_windows_power())
        if probe_asr:
            probe, rtf = run_asr_self_probe(asr_cfg)
            checks.append(probe)
            report.rtf = rtf
        else:
            checks.append(
                PreflightCheck(
                    id="asr_probe",
                    status="skip",
                    message="ASR probe: отключён",
                )
            )
    else:
        checks.append(
            PreflightCheck(
                id="asr_probe",
                status="skip",
                message="ASR probe: пропуск (облегчённый preflight перед live)",
            )
        )

    report.checks = checks
    report.ok = not any(c.status == "fail" for c in checks)
    return report


def format_preflight_text(report: PreflightReport, *, warnings_only: bool = False) -> str:
    lines = [
        f"jazz-scribe preflight {report.version}",
        f"app_home={report.app_home}",
        "",
    ]
    tags = {"ok": "OK  ", "warn": "WARN", "fail": "FAIL", "info": "INFO", "skip": "SKIP"}
    shown = 0
    for c in report.checks:
        if warnings_only and c.status not in {"warn", "fail"}:
            continue
        shown += 1
        tag = tags.get(c.status, c.status.upper()[:4])
        lines.append(f"  {tag} [{c.id}] {c.message}")
        if c.hint:
            lines.append(f"       → {c.hint}")
    if warnings_only and shown == 0:
        lines.append("  (нет предупреждений)")
    lines.append("")
    if report.rtf is not None:
        lines.append(f"rtf={report.rtf:.3f}")
    if report.hours_wav_estimate is not None:
        lines.append(f"hours_wav≈{report.hours_wav_estimate:.1f}")
    lines.append("PASS" if report.ok else "FAIL")
    return "\n".join(lines)


def format_preflight_json(report: PreflightReport) -> str:
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n"


def print_live_preflight_warnings(
    *,
    app_home: Path | None = None,
    url: str | None = None,
    asr: AsrConfig | None = None,
    mock: bool = False,
) -> int | None:
    """Run lightweight preflight before live; print only warn/fail.

    Returns exit code on hard failure, else None (continue live).
    """
    report = run_preflight(
        app_home=app_home,
        url=url,
        asr=asr,
        network=not mock,
        probe_asr=False,
        lightweight=True,
        mock=mock,
    )
    text = format_preflight_text(report, warnings_only=True)
    # Always show header line so operator sees preflight ran.
    print(text, flush=True)
    if not report.ok:
        return 2
    return None
