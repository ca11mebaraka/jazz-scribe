"""Понятные русские сообщения об ошибках с подсказкой действия (live/selftest/QA/CLI)."""

from __future__ import annotations

import sys
import traceback
from dataclasses import dataclass
from typing import TextIO

# Единые коды выхода CLI (документированы в docs/cli-reference-ru.md).
EXIT_OK = 0
EXIT_ERROR = 1  # логический fail / неожиданная ошибка
EXIT_USAGE = 2  # аргументы, отказ, нет секретов, неверная команда


@dataclass(frozen=True, slots=True)
class RuError:
    """Текст для оператора: что случилось + что сделать."""

    code: str
    message: str
    hint: str

    def format(self) -> str:
        return f"{self.message}\n  → {self.hint}"


def emit_cli_error(
    err: RuError,
    *,
    stream: TextIO | None = None,
    debug: bool = False,
    exc: BaseException | None = None,
) -> None:
    """Печать ошибки в stderr; traceback только при --debug."""
    out = stream if stream is not None else sys.stderr
    print(f"ОШИБКА [{err.code}]: {err.format()}", file=out, flush=True)
    if debug and exc is not None:
        traceback.print_exception(type(exc), exc, exc.__traceback__, file=out)


def cli_unexpected(exc: BaseException) -> RuError:
    return RuError(
        code="cli_unexpected",
        message=f"Неожиданная ошибка: {exc}",
        hint="Повторите с --debug для traceback. Сохраните stderr + logs/ "
        "(без .env) и передайте разработчику; см. docs/live-operator-runbook-ru.md.",
    )


def cli_usage(message: str, *, hint: str) -> RuError:
    return RuError(code="cli_usage", message=message, hint=hint)


def cli_unknown_command(cmd: str, *, suggestions: list[str]) -> RuError:
    low = (cmd or "").strip().lower()
    if low == "join":
        hint = (
            "Вход в комнату — команда «live» (алиаса join нет). "
            "См. jazz-scribe live -h и docs/live-operator-runbook-ru.md."
        )
    elif low == "update":
        hint = (
            "Обновление portable zip: scripts\\update-jazz-scribe.cmd "
            "(не подкоманда CLI). Модели: jazz-scribe fetch-models. См. -h."
        )
    elif suggestions:
        hint = f"Возможно, вы имели в виду: {', '.join(suggestions)}. См. jazz-scribe -h."
    else:
        hint = "См. jazz-scribe -h для списка команд."
    return RuError(
        code="cli_unknown_cmd",
        message=f"Неизвестная команда: {cmd!r}.",
        hint=hint,
    )


def missing_ffmpeg() -> RuError:
    return RuError(
        code="missing_ffmpeg",
        message="ffmpeg не найден в PATH.",
        hint="Установите ffmpeg и добавьте в PATH. Для live ASR не обязателен; "
        "нужен для TTS resample в selftest. Проверка: jazz-scribe doctor.",
    )


def missing_asr_model(*, profile: str, models_dir: str) -> RuError:
    return RuError(
        code="missing_asr_model",
        message=f"Модель ASR для профиля «{profile}» не найдена в {models_dir}.",
        hint=f"Скачайте: jazz-scribe fetch-models --profile {profile}. "
        "Проверка диска/манифеста: jazz-scribe doctor.",
    )


def missing_microphone() -> RuError:
    return RuError(
        code="missing_microphone",
        message="Микрофон недоступен или нет прав записи звука.",
        hint="Проверьте права ОС/браузера на микрофон. Для CI/отладки: "
        "jazz-scribe live --mock (без устройства).",
    )


def missing_write_permission(path: str) -> RuError:
    return RuError(
        code="missing_write_permission",
        message=f"Нет прав записи в {path}.",
        hint="Выберите каталог вне Program Files, проверьте антивирус. "
        "Диагностика: jazz-scribe doctor --app-home …",
    )


def asr_deps_error(exc: BaseException) -> RuError:
    return RuError(
        code="asr_deps",
        message=f"Зависимости ASR недоступны: {exc}",
        hint="На portable: проверьте runtime\\python и переустановите zip. "
        "Из исходников: pip install -e '.[asr]' или '.[dev]'.",
    )


def purge_needs_yes() -> RuError:
    return RuError(
        code="purge_needs_yes",
        message="Отказ: purge без подтверждения.",
        hint="Добавьте --yes для удаления или --dry-run для просмотра списка.",
    )


def purge_needs_filter() -> RuError:
    return RuError(
        code="purge_needs_filter",
        message="Не задан фильтр для purge.",
        hint="Укажите --older-than-days и/или --meeting-id.",
    )


def evals_unknown_command(cmd: str | None) -> RuError:
    return RuError(
        code="evals_unknown_cmd",
        message=f"Неизвестная подкоманда evals: {cmd!r}.",
        hint="Доступно: loop, status, fetch-corpus, hillclimb. См. jazz-scribe evals -h.",
    )


def evals_fetch_failed(exc: BaseException) -> RuError:
    return RuError(
        code="evals_fetch_failed",
        message=f"Не удалось скачать корпус: {exc}",
        hint="Проверьте сеть и место на диске. Повторите с --force или смотрите "
        "docs/design/autonomous-eval-loop-ru.md.",
    )


def evals_unsupported_corpus(corpus_id: str) -> RuError:
    return RuError(
        code="evals_unsupported_corpus",
        message=f"Корпус «{corpus_id}» пока не поддерживается fetch-corpus.",
        hint="Используйте sova / sova_rudevices.",
    )


def protocol_write_skipped(exc: BaseException) -> RuError:
    return RuError(
        code="protocol_write_skipped",
        message=f"Протокол не записан: {exc}",
        hint="Транскрипт в meetings/ сохранён. Проверьте --provider / "
        "--protocol-provider и доступность LLM; повторите: "
        "jazz-scribe protocol meetings/<id> (без секретов в командной строке).",
    )


def missing_sdk_key() -> RuError:
    return RuError(
        code="missing_sdk_key",
        message="Нет JAZZ_SDK_KEY — live и selftest --mode live недоступны.",
        hint="Добавьте ключ в .env рядом с jazz-scribe.cmd (или JAZZ_SDK_KEY_FILE). "
        "Значение не логируется. Проверка: jazz-scribe doctor. Без комнаты: live --mock.",
    )


def empty_transcript_for_protocol(meeting_id: str) -> RuError:
    return RuError(
        code="empty_transcript",
        message=f"Встреча «{meeting_id}»: транскрипт пуст — протокол будет почти пустым.",
        hint="Сначала проверьте звук/PCM (events.jsonl, /scribe status). "
        "После появления текста: jazz-scribe protocol --meeting-id …",
    )


def asr_worker_crash(exc: BaseException) -> RuError:
    return RuError(
        code="asr_worker_crash",
        message=f"ASR упал на сегменте, но очередь продолжит работу: {exc}",
        hint="Проверьте логи встречи (events.jsonl → asr_error). "
        "При повторах снизьте --asr-profile до fast или перезапустите live.",
    )


def queue_overflow(*, queued_s: float, limit_s: float, dropped_s: float) -> RuError:
    return RuError(
        code="asr_queue_overflow",
        message=(
            f"Очередь ASR переполнена: ~{queued_s:.1f} с аудио при лимите {limit_s:.0f} с; "
            f"сброшено ~{dropped_s:.1f} с старых сегментов."
        ),
        hint="Ускорьте ASR (--asr-profile fast / --asr-low-memory) или сократите число "
        "говорящих. Уже сброшенный транскрипт в meetings/ сохранён.",
    )


def queue_lag_high(*, lag_s: float, rtf: float | None = None) -> RuError:
    rtf_part = f", RTF≈{rtf:.2f}" if rtf is not None else ""
    return RuError(
        code="asr_queue_lag",
        message=f"Задержка очереди ASR высокая: {lag_s:.1f} с{rtf_part}.",
        hint="Дождитесь догона или перейдите на профиль fast. Смотрите "
        "run_meta.json → max_queue_lag_seconds / median_rtf.",
    )


def disk_low(*, free_mb: float, path: str) -> RuError:
    return RuError(
        code="disk_low",
        message=f"Мало места на диске (~{free_mb:.0f} МБ свободно) у {path}.",
        hint="Освободите место или удалите старые встречи: "
        "jazz-scribe meetings purge --older-than-days 14. Логи ротируются автоматически.",
    )


def disk_full(exc: BaseException, *, path: str) -> RuError:
    return RuError(
        code="disk_full",
        message=f"Не удалось записать в {path}: {exc}",
        hint="Проверьте свободное место и права на папку (без admin). "
        "Антивирус не должен блокировать запись в meetings/ и logs/.",
    )


def wav_corrupt(path: str, detail: str) -> RuError:
    return RuError(
        code="wav_corrupt",
        message=f"Повреждённый или нечитаемый WAV: {path} ({detail}).",
        hint="Перегенерируйте аудио (tts_cli / fixture) или исключите файл из корпуса. "
        "Нужен mono PCM 16-bit; типично 16 кГц.",
    )


def wav_empty(path: str) -> RuError:
    return RuError(
        code="wav_empty",
        message=f"Пустой аудиофайл (нет PCM-кадров): {path}.",
        hint=(
            "Проверьте синтез TTS или запись трека. "
            "Пустые треки пропускаются без падения пайплайна."
        ),
    )


def sample_rate_unusual(*, rate: int, path: str | None = None) -> RuError:
    where = f" ({path})" if path else ""
    return RuError(
        code="sample_rate_unusual",
        message=f"Нестандартная частота дискретизации {rate} Гц{where}.",
        hint="Кадр принят; перед ASR автоматически ресемплируется в 16 кГц mono. "
        "Ожидаемая частота IPC — 16000 (bridge должен ресемплить WebRTC/Opus 48 кГц).",
    )


def sample_rate_mismatch(
    *,
    rate: int,
    expected: int = 16_000,
    path: str | None = None,
) -> RuError:
    """Frame rate differs from the ASR contract (common: Chromium 48 kHz)."""
    where = f" ({path})" if path else ""
    return RuError(
        code="sample_rate_mismatch",
        message=(
            f"Частота кадра {rate} Гц ≠ ожидаемым {expected} Гц{where} "
            "(типично WebRTC/Opus 48 кГц при AudioContext 16 кГц)."
        ),
        hint="Bridge и ASR-gate ресемплируют в 16 кГц; без ресемпла речь звучит "
        "ускоренной и WER резко растёт. Проверьте pcm_stats.ctxSampleRate.",
    )


def is_addr_in_use(exc: BaseException) -> bool:
    """True for Linux/macOS/Windows 'address already in use' on bind."""
    if not isinstance(exc, OSError):
        return False
    win = getattr(exc, "winerror", None)
    if win == 10048:
        return True
    if exc.errno in {48, 98, 10048}:
        return True
    text = str(exc).lower()
    return "address already in use" in text or "уже используется" in text


def port_in_use(port: int, exc: BaseException | None = None) -> RuError:
    detail = f" ({exc})" if exc else ""
    return RuError(
        code="port_in_use",
        message=f"Порт {port} уже занят (address already in use){detail}.",
        hint="Закройте предыдущий live или укажите свободный порт: "
        "--port 8766 (по умолчанию 8765).",
    )


def path_too_long(path: str) -> RuError:
    return RuError(
        code="path_too_long",
        message=f"Путь слишком длинный для Windows: «{path}».",
        hint="Распакуйте jazz-scribe ближе к корню диска, например C:\\jazz-scribe, "
        "без глубокой вложенности. Либо включите LongPathsEnabled.",
    )


def path_not_writable(path: str, exc: BaseException) -> RuError:
    return RuError(
        code="path_not_writable",
        message=f"Нет прав на запись в «{path}»: {exc}",
        hint="Выберите каталог пользователя (не Program Files). Права admin не нужны. "
        "Проверьте кириллицу/пробелы в пути и исключения антивируса.",
    )


def chromium_manual_install_hint(*, with_system_ca: bool) -> str:
    """Platform-specific Chromium install one-liner (no .cmd/PowerShell on POSIX)."""
    if sys.platform == "win32":
        ca = "set NODE_USE_SYSTEM_CA=1 && " if with_system_ca else ""
        return (
            "set PLAYWRIGHT_BROWSERS_PATH=%CD%\\runtime\\browser && "
            f"{ca}"
            "runtime\\node\\node.exe bridge\\node_modules\\playwright-core\\cli.js "
            "install chromium"
        )
    ca = "NODE_USE_SYSTEM_CA=1 " if with_system_ca else ""
    return (
        "PLAYWRIGHT_BROWSERS_PATH=\"$PWD/runtime/browser\" "
        f"{ca}"
        "runtime/node/node bridge/node_modules/playwright-core/cli.js install chromium"
    )


def chromium_blocked(exc: BaseException) -> RuError:
    if sys.platform == "win32":
        prefix = (
            "Добавьте runtime\\browser в исключения антивируса. Если в логе "
            "SELF_SIGNED_CERT_IN_CHAIN — это корпоративный TLS-инспектор (DLP/прокси): "
            "запустите live с --trust-system-ca. Из корня zip вручную: "
        )
    else:
        prefix = (
            "Проверьте доступ к runtime/browser. Если в логе SELF_SIGNED_CERT_IN_CHAIN — "
            "корпоративный TLS-инспектор: запустите live с --trust-system-ca. "
            "Из корня установки вручную: "
        )
    return RuError(
        code="chromium_blocked",
        message=f"Не удалось запустить Chromium для bridge: {exc}",
        hint=prefix
        + chromium_manual_install_hint(with_system_ca=True)
        + ". Затем снова: jazz-scribe live.",
    )


def bridge_reconnect_failed(exc: BaseException) -> RuError:
    return RuError(
        code="bridge_reconnect_failed",
        message=f"Bridge не смог переподключиться к ingest: {exc}",
        hint="Проверьте, что live/ingest слушает порт (по умолчанию 8765) и "
        "файрвол не режет localhost. Частичный transcript.md уже в meetings/. "
        "Перезапустите: jazz-scribe live --meeting-id <тот_же>.",
    )


def shutdown_incomplete(detail: str) -> RuError:
    return RuError(
        code="shutdown_incomplete",
        message=f"Завершение сессии прошло с предупреждением: {detail}",
        hint="Проверьте, что transcript.md и run_meta.json обновились. "
        "При зависании bridge завершите процесс и посмотрите logs/bridge-*.log.",
    )


def cp1252_console() -> RuError:
    return RuError(
        code="cp1252_console",
        message="Консоль Windows не в UTF-8 (часто cp1252/cp866) — риск UnicodeEncodeError.",
        hint="Запускайте через jazz-scribe.cmd (ставит PYTHONUTF8=1) или "
        "`chcp 65001` перед live. Имена с эмодзи всё равно безопасны через _console.",
    )


def chromium_missing(path: str) -> RuError:
    if sys.platform == "win32":
        hint = (
            "Часто виноват карантин антивируса. Исключите runtime\\browser, затем: "
            + chromium_manual_install_hint(with_system_ca=False)
            + ". Admin не нужен. См. docs/live-operator-runbook-ru.md."
        )
    else:
        hint = (
            "Установите Playwright Chromium в runtime/browser: "
            + chromium_manual_install_hint(with_system_ca=False)
            + ". См. docs/live-operator-runbook-ru.md."
        )
    return RuError(
        code="chromium_missing",
        message=f"Chromium не найден в {path}.",
        hint=hint,
    )


def cyrillic_path_ok() -> RuError:
    """Informational success hint (not an error) for self-check notes."""
    return RuError(
        code="cyrillic_path_ok",
        message="Запись по пути с кириллицей и пробелами работает.",
        hint="Держите meetings/logs в профиле пользователя; не используйте Program Files.",
    )


def bridge_crashed_mid_meeting(*, code: int | None = None) -> RuError:
    code_part = f" (код {code})" if code is not None else ""
    return RuError(
        code="bridge_crashed",
        message=f"Bridge оборвался посреди встречи{code_part}.",
        hint="Частичная расшифровка уже в meetings/<id>/transcript.md. "
        "Не удаляйте папку. Снова: jazz-scribe live --meeting-id <id> "
        "(допишет), затем jazz-scribe protocol --meeting-id <id>.",
    )


def network_interrupted() -> RuError:
    return RuError(
        code="network_interrupted",
        message="Похоже на обрыв сети до SaluteJazz / WebRTC.",
        hint="Уже сказанное обычно в transcript.md. Восстановите VPN/сеть и "
        "перезапустите live с тем же --meeting-id. preflight --url … проверит DNS/TLS.",
    )


def run_meta_corrupt(path: str) -> RuError:
    return RuError(
        code="run_meta_corrupt",
        message=f"run_meta.json повреждён или обрезан: {path}.",
        hint="finish() перезапишет метрики атомарно. Если файл пустой после сбоя — "
        "достаточно повторного корректного завершения (Ctrl+C / bridge exit).",
    )


def meeting_resumed(meeting_id: str) -> RuError:
    return RuError(
        code="meeting_resumed",
        message=f"Продолжение той же папки встречи: {meeting_id}.",
        hint="transcript.md / events.jsonl / chat.jsonl дописываются (append). "
        "Не удаляйте папку вручную между перезапусками bridge.",
    )
