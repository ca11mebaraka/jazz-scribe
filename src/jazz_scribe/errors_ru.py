"""Понятные русские сообщения об ошибках с подсказкой действия (live/selftest/QA)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RuError:
    """Текст для оператора: что случилось + что сделать."""

    code: str
    message: str
    hint: str

    def format(self) -> str:
        return f"{self.message}\n  → {self.hint}"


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
        hint="Пайплайн примет кадр как есть; для selftest предпочтителен 16 кГц mono. "
        "При сбоях ASR пересемплируйте WAV до 16000.",
    )


def path_not_writable(path: str, exc: BaseException) -> RuError:
    return RuError(
        code="path_not_writable",
        message=f"Нет прав на запись в «{path}»: {exc}",
        hint="Выберите каталог пользователя (не Program Files). Права admin не нужны. "
        "Проверьте кириллицу/пробелы в пути и исключения антивируса.",
    )


def chromium_blocked(exc: BaseException) -> RuError:
    return RuError(
        code="chromium_blocked",
        message=f"Не удалось запустить Chromium для bridge: {exc}",
        hint="Добавьте runtime\\browser в исключения антивируса и проверьте, "
        "что chrome.exe не удалён карантином. Переустановите: "
        "PLAYWRIGHT_BROWSERS_PATH=%CD%\\runtime\\browser + playwright-core cli install chromium.",
    )


def bridge_reconnect_failed(exc: BaseException) -> RuError:
    return RuError(
        code="bridge_reconnect_failed",
        message=f"Bridge не смог переподключиться к ingest: {exc}",
        hint="Убедитесь, что Python ingest слушает порт (по умолчанию 8765) и "
        "файрвол/антивирус не режет localhost. Перезапустите live.",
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
    return RuError(
        code="chromium_missing",
        message=f"Chromium не найден в {path}.",
        hint="Возможен карантин антивируса. Добавьте runtime\\browser в исключения и "
        "переустановите: PLAYWRIGHT_BROWSERS_PATH=%CD%\\runtime\\browser + "
        "playwright-core cli install chromium. Admin не нужен.",
    )


def cyrillic_path_ok() -> RuError:
    """Informational success hint (not an error) for self-check notes."""
    return RuError(
        code="cyrillic_path_ok",
        message="Запись по пути с кириллицей и пробелами работает.",
        hint="Держите meetings/logs в профиле пользователя; не используйте Program Files.",
    )
