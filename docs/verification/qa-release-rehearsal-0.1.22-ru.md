# Репетиция релиза 0.1.22 (без тега / без bump)

Дата: 2026-12-06 (Europe/Moscow). Пакет остаётся **0.1.21**; кандидат только в Unreleased + dry-run label.

## 1. Dry-run Release workflow

- `release.yml`: `workflow_dispatch` с `dry_run` (default true), `candidate_label`, опционально `compare_builds`.
- Tag push по-прежнему публикует Release; dispatch **не** вызывает `action-gh-release`.
- Verify: GigaAM + torch import, `VERSION`, updater scripts, SHA256SUMS, size soft/hard gates, `doctor` / `--help` / `--version` / offline mock selftest.

## 2. Smoke текущего zip v0.1.21 (локально, Linux)

Источник: GitHub Release `v0.1.21` (`jazz-scribe-0.1.21-win-x64.zip`).

| Проверка | Результат |
|----------|-----------|
| Размер | 440 648 384 B (~421 MiB) ≪ 1.5 GiB soft / 2 GiB hard |
| SHA256 | `d3486324d935b2eeac5d2ae3fcf0c4beef4d051a9a69b590bf320fca0f0681e2` |
| `verify_release_zip.py` | OK (VERSION, updater, gigaam/, torch/, faster_whisper/) |
| Распаковка | `/tmp/jazz-scribe-extract`, VERSION=`0.1.21` |
| Updater `-DryRun` (pwsh 7.7) | OK; `-Force -DryRun` показывает URL релиза |
| Source `doctor` / `--help` / `--version` | OK |
| `selftest --mode offline --perfect-hyp --asr mock` | pass WER=0 (без сети) |

Win `python.exe` из zip на Linux не исполняется (PE32+) — полный runtime smoke в Actions dry-run.

**Замечание:** у тега v0.1.21 ещё не было asset `SHA256SUMS` (добавлено позже); dry-run 0.1.22 обязан его выкладывать в artifact.

## 3. Воспроизводимость

- Пины: `requirements/ci.txt`, `requirements/portable-asr.txt` (`torch==2.5.1`, `torchaudio==2.5.1`), `bridge/package-lock.json`.
- Инструменты: `portable_manifest.py`, `compare_portable_builds.py`.
- Локально: два манифеста одного zip → `ok=true`, 0 drift.
- Полный double-build: `workflow_dispatch` + `compare_builds=true` → `dist/repro-drift.json` в artifact (состав/freeze; zip sha может отличаться из‑за mtime).

## 4. Pre-release checklist

`scripts/release_checklist.py --candidate 0.1.22`:

- CHANGELOG `[0.1.21]` + `[Unreleased]`
- docs ссылаются на 0.1.21
- нет TODO/FIXME в публичных `docs/` (verification/research исключены)
- локальные markdown-ссылки живые
- requirements pins
- nightly: soft (ещё не было schedule runs на момент проверки)
- подключён в CI Lint (`--skip-network`)

## 5. Команды для повторения

```bash
python scripts/release_checklist.py --candidate 0.1.22 --skip-network
python scripts/verify_release_zip.py jazz-scribe-0.1.21-win-x64.zip --expect-version 0.1.21
pwsh -File scripts/update-jazz-scribe.ps1 -InstallDir /path/to/extract -Force -DryRun
# GitHub UI: Release → Run workflow → dry_run=true, candidate_label=0.1.22-candidate
```

Runbook: [`docs/runbook/release-windows-ru.md`](../runbook/release-windows-ru.md).

## 6. Workflow dispatch

Попытка `workflow_dispatch` через integration token → **HTTP 403** (`Resource not accessible by integration`).  
Запуск dry-run: GitHub UI → Actions → **Release** → Run workflow  
(`dry_run=true`, `candidate_label=0.1.22-candidate`, при необходимости `compare_builds=true`).

Код dry-run уже в `main` (`release.yml`).
