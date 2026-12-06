# Готовность релиза 0.1.23

Дата: 7 декабря 2026, Europe/Moscow. Это памятка, не bump и не тег.

Сейчас в `main` пакет **0.1.22**. Ночной прогон `cc993d2` (PR 168, 02:16 MSK): pytest **1157 passed, 2 skipped**, `test_path_sanitize_invariants` зелёный, ruff, `scan-secrets`, `release_checklist.py --skip-network` и selftest offline wer 0. Тег не ставился.

Проверка кандидата без смены версии на этом же дереве:

```bash
python scripts/release_checklist.py --candidate 0.1.23 --skip-network
```

Результат: `package_version=0.1.22 candidate=0.1.23`, PASS, в `[Unreleased]` уже есть заметки.

## Откуда ставить версию

Только от актуального `origin/main` после `git fetch`. Не от PR 118.

PR 118 («release: bump package to v0.1.23 for Windows candidate») открыт, голова `befffa3`, последнее обновление 6 декабря 2026, 23:15 MSK. Это дерево старше ночных фиксов (Windows-надёжность, VAD, глоссарий, kick, имена папок). Его не мержить, не перебазировать «как есть» и не копировать из него номер версии. Если bump понадобится, новая ветка от свежего `main`, а 118 закрыть как устаревший.

## Что должно попасть в bump

Весь блок `## [Unreleased]` из `CHANGELOG.md` на момент bump, целиком, в новую секцию `## [0.1.23] - <дата>`. Сверху остаётся пустой `## [Unreleased]`. Секцию `[0.1.22]` не удалять.

На 7 декабря в Unreleased уже лежат, среди прочего:

- Windows: повтор `os.replace` при share lock, межпроцессный lock папки встречи, Ctrl+Break, консоль cp866/cp1251.
- VAD: короткий «Ок»/«Угу» не теряется на `flush`.
- Глоссарий: IT-фонетика в default; голые «джира»/«онколл» убраны из default; битый и пустой файл не роняет полировку.
- Live: `kicked` ставит `left_at`; ложное «Продолжение той же папки» на новой папке убрано.
- Имя папки: не `.`, не `Анна-` после `Анна...`, срез 120 символов не оставляет точку, пробел или дефис на конце.

Перед коммитом ещё раз прочитать Unreleased: к утру список мог вырасти.

## Какие файлы менять

Обязательно, иначе `release_checklist.py` или pytest упадут:

| Файл | Что |
|------|-----|
| `pyproject.toml` | `version = "0.1.23"` |
| `src/jazz_scribe/__init__.py` | `__version__ = "0.1.23"` |
| `CHANGELOG.md` | перенос Unreleased, новая пустая секция сверху |
| `README.md` | упоминание 0.1.23 (чек-лист ищет версию здесь) |
| `packaging/README.txt` | то же |
| `docs/runbook/portable-windows.md` | то же |
| `tests/test_smoke.py` | `__version__ == "0.1.23"` |
| `tests/test_release_checklist.py` | `package_version == "0.1.23"` |
| `tests/test_cli_help_regression.py` | `--version` печатает 0.1.23 |
| `tests/test_morning_gap_round10.py` | только строка `__version__ == "0.1.22"`. Сравнения `0.1.22 < 0.1.23-rc.1 < 0.1.23` не трогать |

Не менять в том же bump:

- Фонетику в `src/jazz_scribe/asr/polish.py`: «ноль один двадцать два» остаётся `0.1.22`. Это уже сказанная версия, не номер пакета. Тесты `test_glossary_abbr_numbers.py` и `test_glossary_explain.py` на этом стоят.
- Фикстуры `tests/test_verify_release_zip.py` с байтами `0.1.22`.
- Исторические заметки в `docs/verification/` про 0.1.21 и 0.1.22.
- Пин `torch==2.5.1` / `torchaudio==2.5.1` в `requirements/portable-asr.txt`. Подъём torch — отдельное решение, не этот релиз.
- Тег, GitHub Release, Authenticode.

Поиск перед коммитом: `rg -n "0\\.1\\.22" --glob '!docs/verification/**'`. Каждое совпадение либо сознательно оставлено, либо обновлено.

## Шаги

1. `git fetch origin main`. Ветка от этого HEAD, не от PR 118.
2. Перенести changelog и поднять версию в двух исходниках и трёх документах. Поправить пины тестов из таблицы.
3. Локально, без секретов комнаты:

```bash
python scripts/release_checklist.py --skip-network
python -m pytest -q --tb=line
python -m ruff check src tests
python scripts/scan-secrets.py --fail
```

Чек-лист должен показать `package_version=0.1.23`. `--candidate 0.1.23` после bump не нужен: кандидат больше не «следующий», пакет уже он.

4. PR в `main`. Дождаться зелёного CI: lint, py3.11–3.13, pwsh. Job Package на PR пропускается. Это нормально.
5. После squash в `main` тот же push собирает portable zip. Проверить `VERSION` внутри zip = `0.1.23`.
6. Репетиция без тега: Actions → Release → Run workflow, `dry_run=true`, `candidate_label=0.1.23-candidate`. Имя artifact не путать с именем zip: zip станет `jazz-scribe-0.1.23-win-x64.zip` только когда пакет уже 0.1.23. Рядом должны быть `SHA256SUMS` и `*.zip.sha256`.
7. На скачанном zip:

```bash
python scripts/verify_release_zip.py path/to/jazz-scribe-0.1.23-win-x64.zip --expect-version 0.1.23
python scripts/release_checklist.py --skip-network --zip path/to/jazz-scribe-0.1.23-win-x64.zip
```

8. Windows, без прав администратора, без ffmpeg/sox в PATH: `jazz-scribe.cmd --version` печатает 0.1.23, `--self-check`, `doctor`, `selftest --mode offline --perfect-hyp --asr mock --corpus smoke_ru`. Updater: `scripts\update-jazz-scribe.cmd -DryRun` и `-Force -DryRun`. Без `-AllowPrerelease` кандидат `0.1.23-rc.1` не выбирается.
9. Тег `v0.1.23` только на тот `origin/main`, с которого собран зелёный dry-run. Push тега публикует GitHub Release. Если тег не на HEAD `main`, workflow не должен выпускать релиз.

## Что нельзя забыть

- PR 118 устарел. Версию не брать оттуда.
- Ночной QA тег не ставит и релиз не публикует.
- В zip не должно быть `.env`, ключа SDK и пароля комнаты.
- Подпись Authenticode / `signtool` в 0.1.23 нет. Есть SHA256.
- Размер zip: soft ≤ 1.5 GiB, hard ≤ 2 GiB.
- `compare_builds=true` на dry-run долгий. Разный sha256 архива из-за mtime допустим. Разный состав файлов или pip freeze — нет.
- Прогон чек-листа без `--skip-network` перед тегом смотрит nightly. Это soft: красный nightly не блокирует скрипт, но его надо прочитать.
- Живые пункты каталога (микрофон, комната, обрыв сети) этим bump не закрываются.

Runbook сборки: [`docs/runbook/release-windows-ru.md`](../runbook/release-windows-ru.md). Репетиция 0.1.22: [`qa-release-rehearsal-0.1.22-ru.md`](qa-release-rehearsal-0.1.22-ru.md).
