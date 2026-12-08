# Релиз portable Windows (runbook)

Цель: воспроизводимый zip `jazz-scribe-<ver>-win-x64.zip` с Whisper + GigaAM (CPU torch), updater и SHA256 — без секретов в артефактах.

## Кандидат (репетиция, без тега)

После bump пакета до `0.1.23` репетиция — dry-run без тега. Кандидат-лейбл артефакта:

- `CHANGELOG.md` → секция `[0.1.23]`, сверху пустой `[Unreleased]`
- GitHub Actions → workflow **Release** → `workflow_dispatch` с `dry_run=true`, `candidate_label=0.1.23-candidate`

```bash
# Локально (линт чек-листа, без сети):
python scripts/release_checklist.py --skip-network

# Структурная проверка уже собранного zip (Linux OK):
python scripts/verify_release_zip.py path/to/jazz-scribe-*-win-x64.zip --expect-version 0.1.23
```

Dry-run на GitHub (полная сборка на `windows-latest`, **без** Create Release):

1. Actions → Release → Run workflow  
2. `dry_run=true`, `candidate_label=0.1.23-candidate`  
3. Опционально `compare_builds=true` (две полные сборки + drift; долго)  
4. Скачать artifact `jazz-scribe-win-x64-0.1.23-candidate` (zip + `.sha256` + `SHA256SUMS`)

Ожидания в zip:

| Элемент | Проверка |
|---------|----------|
| `VERSION` | совпадает с `pyproject` на момент сборки |
| `scripts/update-jazz-scribe.ps1` (+ `.cmd`) | updater |
| `runtime/python` + `gigaam` + CPU `torch` | `import gigaam, torch` |
| `SHA256SUMS` / `*.zip.sha256` | рядом с zip в Release/artifact (**не** Authenticode / `signtool` — отдельный тикет + сертификат заказчика) |
| Размер | soft ≤ 1.5 GiB, hard ≤ 2 GiB (лимит GitHub asset) |
| CPU torch | pin `2.5.1` в portable-asr; bump >2.5.1 — отдельный регресс |

## Публикация тега (только после зелёной репетиции)

1. Поднять `version` в `pyproject.toml`, перенести `[Unreleased]` → `## [x.y.z] - date`  
2. `git tag vX.Y.Z` **только** на `origin/main` HEAD  
3. Push tag → workflow Release (не dry-run) создаёт GitHub Release и прикрепляет zip + checksums  
4. Не публиковать, если tag ≠ main HEAD (guard в workflow)

## Smoke после распаковки (Windows)

```bat
jazz-scribe.cmd --help
jazz-scribe.cmd --version
jazz-scribe.cmd doctor
jazz-scribe.cmd --self-check
jazz-scribe.cmd selftest --mode offline --perfect-hyp --asr mock --corpus smoke_ru
scripts\update-jazz-scribe.cmd -DryRun
scripts\update-jazz-scribe.cmd -Force -DryRun
```

На Linux: распаковка + `pwsh scripts/update-jazz-scribe.ps1 -InstallDir <extract> -Force -DryRun`; win `python.exe` не запускается — runtime smoke только на Windows / в CI dry-run.

## Воспроизводимость

- Пины: `requirements/ci.txt`, `requirements/portable-asr.txt`, `bridge/package-lock.json`  
- `scripts/portable_manifest.py` + `scripts/compare_portable_builds.py`  
- Dry-run с `compare_builds=true` пишет `repro-drift.json` в artifact  

Допустимо: разный `zip_sha256` из‑за mtime внутри архива; **недопустимо**: разный набор файлов / sha256 содержимого / pip freeze.

## Чек-лист в CI

Job Lint вызывает:

```bat
python scripts/release_checklist.py --skip-network
```

Перед настоящим тегом прогоните тот же скрипт без `--skip-network` (nightly status — soft) и с `--zip` на dry-run артефакт.

## Связанные документы

- [`portable-windows.md`](portable-windows.md) — раскладка zip  
- [`update-windows-ru.md`](update-windows-ru.md) — updater  
- [`release-channels-ru.md`](release-channels-ru.md) — каналы full + logic (выпуск, `-Mode`, откат)  
- [`docs/licenses-ru.md`](../licenses-ru.md) — лицензии / SBOM  
- ADR-0004 packaging (architecture)  
