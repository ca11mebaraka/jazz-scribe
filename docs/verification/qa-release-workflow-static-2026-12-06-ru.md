# Статический разбор Release workflow + updater (без UI) — 2026-12-06

Проверено по коду tip `main` + `release_checklist.py --candidate 0.1.22 --skip-network` (**PASS**).  
`workflow_dispatch` через API по-прежнему **403** для integration token → полный dry-run только UI.

## Release workflow (`.github/workflows/release.yml`)

| Шаг | Поведение | Оценка |
|-----|-----------|--------|
| Trigger | tag `v*` **или** `workflow_dispatch` (`dry_run`, `candidate_label`, `compare_builds`) | OK |
| Tag vs main | на `push` отказывает, если tag ≠ `origin/main` HEAD | OK |
| Build | `package-windows.ps1 -SkipBrowser` (**с GigaAM/torch**, без SkipGigaAM) | OK для релиза |
| Size gates | soft 1.5 GiB warn / hard 2 GiB fail | OK |
| Состав zip | `jazz-scribe.cmd`, `VERSION`, updater scripts, python.exe, join_host.bundle.js | OK |
| Imports | faster_whisper + ctranslate2 + **gigaam** + torch | OK |
| Smoke | self-check (whisper+gigaam), doctor, help/version, offline mock selftest, live ASR→secrets (`JAZZ_SKIP_PREFLIGHT=1`) | OK (после фикса preflight) |
| Checksums | `*.zip.sha256` + `SHA256SUMS` | OK — «подпись» = SHA256, **не** Authenticode |
| Artifact upload | всегда (в т.ч. dry-run); имя `jazz-scribe-win-x64-${candidate_label\|\|release}` | OK |
| GitHub Release publish | **только** `if: github.event_name == 'push'` (тег) | OK: dry-run не публикует |
| Code signing | нет `signtool` / Authenticode | Ожидаемо; зафиксировать в runbook при необходимости корпоративного подписывания |

### Имена артефактов

- Zip внутри dist: `jazz-scribe-$Version-win-x64.zip`, где `$Version` из **`pyproject.toml`** (сейчас `0.1.21`).
- `candidate_label=0.1.22-candidate` меняет **только** имя Actions artifact, **не** имя zip.
- После bump до 0.1.22 и тега `v0.1.22` zip станет `jazz-scribe-0.1.22-win-x64.zip`.

### Repro

- `compare_builds=true` → второй build + `compare_portable_builds.py` → `dist/repro-drift.json` в artifact.

## Windows updater (`scripts/update-jazz-scribe.ps1`)

| Проверка | Результат |
|----------|-----------|
| Regex актива | `^jazz-scribe-(ver)-win-x64\.zip$` — совпадает с `0.1.21` / `0.1.22` / semver-prerelease |
| Checksums | ищет companion `SHA256SUMS`, `SHA256SUMS.txt`, `*.sha256` + API `digest` | совпадает с Release write step |
| Сохраняет | `models/`, `meetings/`, `logs/`, `runtime/browser`, `.env`, конфиги | OK (тесты `test_update_jazz_scribe.py`) |
| Релиз v0.1.21 на GitHub | актив только `jazz-scribe-0.1.21-win-x64.zip` (~421 MiB), **без** SHA256SUMS | updater всё ещё качает по size/digest API; для 0.1.22 SUMS обязателен |

**Вывод:** скрипт обновления актуален к схеме имён 0.1.22. Не требует правок до bump. Не путать Actions artifact name (`…-0.1.22-candidate`) с GitHub Release asset (имя zip = версия пакета).

## Локальные команды (без UI)

```bash
python scripts/release_checklist.py --candidate 0.1.22 --skip-network
# PASS на tip

# после скачивания zip кандидата / v0.1.21:
# python scripts/verify_release_zip.py path/to.zip --expect-version 0.1.21
# pwsh -File scripts/update-jazz-scribe.ps1 -InstallDir <extract> -Force -DryRun
```

Утро: Actions → Release → `dry_run=true`, `candidate_label=0.1.22-candidate`.
