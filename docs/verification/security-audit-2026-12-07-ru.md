# Security-аудит jazz-scribe (2026-12-07)

Репозиторий: `ca11mebaraka/jazz-scribe`.  
Цель: перед живыми конференциями проверить утечки секретов, недоверенный ввод, update/модели, cloud egress, зависимости, права файлов.  
Ограничения: без тегов/релизов; PR 118 не трогали; фиксы — малыми PR от `main`, без смены публичных дефолтов.

База аудита: `main` на момент сдачи (после мержей security-фиксов ниже). Предыдущий ночной проход: [`qa-night-ci-security-2026-12-06-ru.md`](qa-night-ci-security-2026-12-06-ru.md).

## Метод

- Статический обзор: `secret_scrub`, `logging_setup`, bridge `process_guards`/`sdk_session`, `session_id`/`MeetingStore`, `models_fetch`, `update-jazz-scribe.ps1`, LLM `allow_cloud`, `fs_security`, selftest reports.
- Воспроизведение каждой находки failing-тестом → минимальный фикс → CI → merge в `main`.
- Зависимости: `pip-audit --path <site-packages>` (0 CVE на установленном стеке); `npm audit` в `bridge/` (только moderate в dev-dep `c8`/`glob`/`minimatch`).

## Сводка находок

| ID | Тема | Severity | Статус | PR |
|----|------|----------|--------|-----|
| S1 | Path traversal в `fetch_models` (`path: ../…`, `.` → `models.partial`) | High | Исправлено | [#120](https://github.com/ca11mebaraka/jazz-scribe/pull/120) |
| S2 | Cleartext `http://` для удалённых model URL + unsafe redirect downgrade | Medium | Исправлено (на `main` через повторную подачу) | [#139](https://github.com/ca11mebaraka/jazz-scribe/pull/139) (повтор; #129 ушёл не в `main`) |
| S3 | `LATEST` писал сырой id; `chat.md` header мог получить `\n` из id | Medium | Исправлено | [#126](https://github.com/ca11mebaraka/jazz-scribe/pull/126) |
| S4 | Логи: `RedactingFormatter` не маскировал `?psw=` и значения env-секретов | Medium | Исправлено | [#128](https://github.com/ca11mebaraka/jazz-scribe/pull/128) |
| S5 | Selftest report: free-text в `notes`/`failed_checks` без `scrub_text` | Medium | Исправлено | [#138](https://github.com/ca11mebaraka/jazz-scribe/pull/138) |
| R1 | Updater продолжает установку, если SHA256 отсутствует (только size) | Medium residual | Не меняли дефолт | — |
| R2 | npm moderate в `c8`→`glob`/`minimatch` (devCoverage) | Low residual | Force-fix ломает c8 major | — |
| R3 | Windows ACL hardening вне scope `fs_security` (POSIX 0600/0700) | Info | Как задумано | — |

PR 118 (bump 0.1.23) не изменялся.

## Детали исправлений

### S1 — `models_fetch` path confinement

**Было:** `models_dir / "../escape.bin"` писал файл вне `models/`. Путь `.` проходил `relative_to` и через `with_suffix(".partial")` создавал sibling `models.partial`.

**Стало:** `_safe_model_path` отклоняет absolute / пустые / `.` / `..` сегменты и escape за `models_dir`.

**Тесты:** `test_fetch_models_rejects_path_traversal`, `test_fetch_models_rejects_dot_and_empty_segments`.

### S2 — HTTPS для скачивания моделей

**Было:** любой `http://` URL из манифеста принимался; `urlopen` следовал редиректам без повторной проверки схемы.

**Стало:** HTTPS обязателен вне loopback; `_SafeRedirectHandler` + проверка final URL.

**Тесты:** `test_fetch_models_rejects_non_loopback_http`, `test_fetch_models_rejects_http_downgrade_redirect`.  
Packaged `models.manifest.json` по-прежнему с пустыми профилями — поведение по умолчанию не меняется.

> Примечание: первый PR #129 смержился в base-ветку #120 (стек), а не в `main`. Коммиты повторно поданы как #139 на `main`.

### S3 — LATEST / chat header

**Было:** `write_latest_pointer` писал `../../../etc/passwd` как есть; `MeetingStore` передавал сырой `meeting_id` в заголовок `chat.md` (newline → вторая markdown-строка).

**Стало:** write/read LATEST через `sanitize_meeting_folder_name` (в т.ч. `..` → `-`); header использует `self.meeting_id`.

**Тесты:** `test_latest_pointer_sanitizes_traversal`, `test_meeting_store_chat_header_uses_sanitized_id`.

### S4 — логи приложения

**Было:** форматтер редakтил только `api_key|token|password|…=value`, не `?psw=` и не значения из env.

**Стало:** `RedactingFormatter` → `scrub_text`; расширен `_ASSIGNMENT` (`api_key`, `secret`, `authorization`, `JAZZ_ROOM_PSW`).

**Тест:** `test_redacting_formatter_masks_psw_and_env_secrets`.

### S5 — selftest reports

**Было:** `scrub_secrets` дропал только ключи; строки в notes сохраняли секреты.

**Стало:** строковые листья проходят `scrub_text`.

**Тест:** `test_selftest_report_scrubs_free_text_secret_values`.

## Что уже было в порядке (подтверждено)

- Bridge: `scrubSecretText` / `scrubArgv` / `safeDetail`; page console фильтрует password/token; `liveConfigStatus` только boolean/length.
- Dual-join / selftest: `redact_secret_text` для `psw=` / Bearer / env keys.
- Chat `/scribe`: ACL whitelist по умолчанию, rate-limit, `chat_sanitize` для имён/текста (wave4 тесты).
- LLM: `allow_cloud=false` по умолчанию; remote `base_url` без флага → `ValueError`; HTTP helper не логирует тела/ключи.
- Updater: GitHub HTTPS API, zip-slip (`Expand-SafeArchive`), size+SHA256 когда доступен, backup/rollback, token только из env.
- Meeting artifacts: `restrict_dir`/`restrict_file` (POSIX 0700/0600).
- GigaAM temp wav: `mkstemp` + unlink в `finally` (POSIX mode 0600 по умолчанию).
- `scan-secrets.py --fail` в CI lint.

## Cloud egress (`--allow-cloud` / `allow_cloud`)

| Канал | Default | Что уходит | Защита |
|-------|---------|------------|--------|
| LLM protocol (`openai_compatible` / gigachat / hybrid*) | off | Транскрипт/промпт на `base_url` | `LlmConfig.validate`; ключ только из env имени |
| Selftest cloud TTS | off | Аудио/текст к TTS | `CloudTtsProvider(allow_cloud=False)` raises |
| Model fetch | on (по команде) | GET манифест-URL | SHA256 + HTTPS (#139) |
| Live Jazz SDK | on (live) | Join/media к SaluteJazz | Секреты в env/Cursor Secrets, не в логах |

## Остаточные риски (не блокеры лайва)

1. **Updater без SHA256 asset** (R1): для старых релизов без digest/`SHA256SUMS` установка идёт по size. Для 0.1.22+ checksums публикуются; fail-closed сознательно не включали (смена поведения для старых zip).
2. **npm moderate в c8** (R2): только test/coverage toolchain; runtime bridge не тянет.
3. **Windows ACL** (R3): owner-only chmod на NT no-op; полагаемся на профиль пользователя portable-установки.
4. **Скомпрометированный локальный `.env` / Cursor Secret** — вне кода; операторский риск.

## Проверки перед лайвом (оператор)

```bat
python -m pytest tests/test_models_fetch.py tests/test_logging_setup.py tests/test_session_id.py tests/test_privacy_scrub.py tests/test_roster_and_store.py -q
python scripts/scan-secrets.py --fail
```

Секреты комнаты и SDK — только Cursor Secrets / локальный `.env` рядом с `jazz-scribe.cmd`. Не вставлять в чат, issues, selftest reports.

## Итог для координатора

- **Найдено:** path traversal моделей; cleartext/redirect download; сырой LATEST/header; утечки `psw=` в логах и free-text selftest reports; residual updater SHA256 / npm c8.
- **Исправлено в `main`:** #120, #126, #128, #138; HTTPS повторно как #139 (ожидает/получил merge на момент сдачи — см. статус PR).
- **Риск остаётся:** updater size-only без checksum; npm dev moderate; Windows ACL out of scope.
