"""Secret loading helpers. Never log secret values."""

from __future__ import annotations

import os
from pathlib import Path


class SecretMissingError(RuntimeError):
    """Raised when a required secret is not configured."""


def jazz_sdk_key_status() -> tuple[bool, int]:
    """Return (present, length) for JAZZ_SDK_KEY without exposing the value."""
    value = os.environ.get("JAZZ_SDK_KEY")
    if value is None or value == "":
        return False, 0
    return True, len(value)


def typesafe_api_key_status(env_name: str = "TYPESAFE_API_KEY") -> tuple[bool, int]:
    """Return (present, length) for TYPESAFE_API_KEY without exposing the value."""
    value = os.environ.get(env_name)
    if value is None or value == "":
        return False, 0
    return True, len(value)


def load_jazz_sdk_key(*, key_file_env: str = "JAZZ_SDK_KEY_FILE") -> str:
    """Load SaluteJazz Studio key from env or optional external file.

    Order:
    1. ``JAZZ_SDK_KEY`` environment variable
    2. File path from ``JAZZ_SDK_KEY_FILE`` (outside the repo; gitignored names)

    The returned value must not be written to logs, transcripts, or issues.
    """
    env_value = os.environ.get("JAZZ_SDK_KEY")
    if env_value:
        return env_value.strip()

    file_path = os.environ.get(key_file_env)
    if file_path:
        path = Path(file_path)
        if not path.is_file():
            raise SecretMissingError(
                f"{key_file_env} задан, но файл отсутствует (missing) или это не файл. "
                "Проверьте путь; значение ключа в логи не попадёт."
            )
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            raise SecretMissingError(
                f"{key_file_env} указывает на пустой (empty) файл. "
                "Запишите ключ Studio в файл вне git или задайте JAZZ_SDK_KEY."
            )
        return text

    raise SecretMissingError(
        "JAZZ_SDK_KEY не задан (и JAZZ_SDK_KEY_FILE пуст). "
        "Добавьте ключ Studio в .env / окружение / gitignored-файл; "
        "не вставляйте в чат и не коммитьте. Проверка: jazz-scribe doctor."
    )
