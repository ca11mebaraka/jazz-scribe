# Лицензии зависимостей и данных (jazz-scribe)

Краткая сводка для portable Windows-сборки и разработки. Продукт — **MIT** (`LICENSE`).  
Полный машинный перечень компонентов (по возможности): [`packaging/sbom.json`](../packaging/sbom.json) (генерируется `scripts/generate-sbom.py`).

## Код продукта

| Компонент | Лицензия | Примечание |
|-----------|----------|------------|
| jazz-scribe (этот репозиторий) | MIT | Исходники, CLI, selftest, evals harness |
| bridge (`bridge/`) | MIT (как часть репозитория) | SaluteJazz Web SDK — см. ниже |

## Runtime в portable zip

| Компонент | Лицензия | Источник / условие |
|-----------|----------|--------------------|
| Embeddable CPython 3.12 | PSF | [python.org](https://www.python.org) embeddable package |
| Node.js (portable) | MIT | [nodejs.org](https://nodejs.org) win-x64 zip |
| Playwright **Chromium** | BSD-3-Clause (Chromium) + доп. notices | Ставится в `runtime/browser` (опционально; CI `-SkipBrowser`). Не коммитим бинарники. Соблюдайте [Chromium licenses](https://chromium.googlesource.com/chromium/src/+/main/LICENSE) |
| faster-whisper / CTranslate2 | MIT | Optional extra `asr-whisper` |
| PyTorch / torchaudio (CPU) | BSD-style (Meta) | Ставятся с `https://download.pytorch.org/whl/cpu` (не CUDA) для GigaAM |
| **GigaAM** (`gigaam` PyPI) | см. пакет / карточку модели | RU ASR; веса **не** в zip — скачиваются при первом запуске (~449 МиБ `v2_rnnt`). Проверьте лицензию модели на Hugging Face / у правообладателя перед коммерческим распространением весов |

## Данные и корпуса

| Набор | Лицензия | Использование |
|-------|----------|----------------|
| Selftest fixtures (WAV/JSON в пакете) | MIT (репозиторий) | Синтетика / эсперанто для CI |
| **SOVA RuDevices** (evals corpus) | **CC BY 4.0** | Только opt-in: `evals fetch-corpus sova`. Аудио **не** в git; манифест id+sha256 в `evals/corpora/sova_rudevices/`. Атрибуция: SOVA / RuDevices, CC BY 4.0 |
| Hugging Face Whisper CT2 packs | Зависит от репозитория модели (часто MIT / Apache-2.0) | Скачивание в `models/faster-whisper` пользователем |

## Node bridge (npm)

Точные версии — `bridge/package-lock.json`. Основные runtime:

| Пакет | Лицензия (ориентир) |
|-------|---------------------|
| `@salutejs/jazz-sdk-web` / `-plugins` | Лицензия SaluteJazz SDK (см. npm / Сбер) |
| `playwright-core` | Apache-2.0 |
| `rxjs`, `immer`, `ditox`, и др. | MIT / Apache-2.0 (см. `node_modules/*/LICENSE`) |

Перед релизом: `cd bridge && npm ls` / `npm license` (при наличии) и сверка с lock-файлом.

## Секреты и персональные данные

Ключи (`JAZZ_SDK_KEY`, `TYPESAFE_API_KEY`, пароли комнат) **не** являются лицензируемым ПО и не должны попадать в git, SBOM или CI-логи. См. [`privacy.md`](privacy.md).

## Обновление этой сводки

1. `python scripts/generate-sbom.py`
2. При смене ASR-стека / корпуса — обновить таблицы выше.
3. Не коммитить веса моделей и Chromium binaries.
