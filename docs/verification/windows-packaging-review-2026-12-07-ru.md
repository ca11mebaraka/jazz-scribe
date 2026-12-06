# Windows packaging review — 2026-12-07 (перед лайвом)

Проверка **без Windows-железа** portable-сборки jazz-scribe перед конференцией.
База: `main` после merge PR #117 (GigaAM wav без ffmpeg / WinError 2).
PR 118 (bump 0.1.23) и PR 119 (QA use-cases) **не трогались**; теги и GitHub Release **не ставились**.

## Что проверено

| Область | Метод | Результат |
|---------|--------|-----------|
| `scripts/package-windows.ps1` | чтение + Pester `tests/powershell/PackageWindows.Tests.ps1` | PASS (15 Pester) |
| PSScriptAnalyzer (pwsh 7.4.6, модуль 1.25.0) | `Invoke-ScriptAnalyzer` | **0 Error**; Warnings = `Write-Host` / стиль (ожидаемо для packager) |
| `.github/workflows/release.yml` | статика + усиленные import-gates | OK |
| Состав zip (`verify_release_zip.py`) | обязательные пути + маркеры site-packages | усилено (spike ESM, onnxruntime, ctranslate2, numpy, `.ps1`) |
| Внешние бинарники в **нашем** коде | grep `ffmpeg/sox/ffprobe/espeak/piper/git/curl/powershell` | см. таблицу ниже |
| ABI `numpy` / `torch` / `onnxruntime` / `ctranslate2` | pin в `requirements/portable-asr.txt` + runtime gate в self-check | OK после фикса |
| Кириллица / пробелы / кодировка консоли | существующие self-check + новые long-path warn | OK |
| Self-check / doctor / offline selftest | unit + workflow smoke-список | OK (live ASR smoke — только на Windows/CI Release) |

## Внешние бинарники (portable)

| Бинарь | Где | Нужен для live? | Поведение без бинаря |
|--------|-----|-----------------|----------------------|
| **ffmpeg / sox / ffprobe** | gigaam 0.1.0 `load_audio` (сторонний) | **Нет** после PR #117 | `GigaAMEngine` подменяет loader на stdlib `wave` (+ optional soundfile) |
| ffmpeg | `audio_path` Opus-like, `selftest/tts` resample | Нет | fallback на pure Python |
| espeak-ng / piper | selftest TTS providers | Нет | live/offline fixture/silence/mock не вызывают |
| node | bridge / live / dual-join | **Да** | portable `runtime\node\node.exe` в zip; self-check FAIL если нет |
| powershell | `cpuinfo` (число ядер), updater | Желателен | на Windows обычно есть; packager/updater на CI — pwsh |
| git / curl | не в runtime live-пути | Нет | updater: `Invoke-WebRequest` / GitHub API |
| Chromium | Playwright | **Да** для live join | `runtime\browser` (или first-run install); doctor/self-check WARN |

**Вывод:** для `live` + GigaAM/Whisper **ffmpeg в zip не нужен**. Doctor WARN без ffmpeg — информационный, не блокер лайва.

## Версии ASR (portable pin)

Из `requirements/portable-asr.txt` / `package-windows.ps1`:

- `torch==2.5.1`, `torchaudio==2.5.1` (CPU index pytorch.org)
- `numpy>=1.26,<2` (после gigaam: onnxruntime **1.17.3** ломается на NumPy 2.x)
- `gigaam>=0.1.0`, `faster-whisper>=1.0` (+ `ctranslate2` транзитивно)

Build-time: `Test-PortableAsrImports` pre/post trim.  
Runtime (этот PR): `portable_asr_abi_status` в `--self-check` FAIL на portable, если numpy major ≥ 2 или нет onnxruntime/ctranslate2/torch.

## Исправлено в этом PR

1. `jazz-scribe.ps1` — `PYTHONUTF8=1` / `PYTHONIOENCODING=utf-8` (как в `.cmd`).
2. `package-windows.ps1` — UTF-8 env на smoke self-check; `utf8NoBOM` для temp ASR-import скрипта на pwsh 6+; убран trailing whitespace.
3. `self_check` + `asr_deps.portable_asr_abi_status` — ABI gate + long-path WARN.
4. `verify_release_zip.py` + Release workflow — spike ESM, onnxruntime/numpy major, ctranslate2.
5. doctor hint: ffmpeg явно опционален для live GigaAM.

Тесты: `tests/test_portable_asr_abi.py`, `tests/test_verify_release_zip.py`, `tests/test_launcher_utf8_env.py`, Pester package suite.

## Риски без правки кода (проверка заказчику на Windows)

Точные шаги после распаковки zip, собранного с tip `main` (или кандидата ≥ фикса ffmpeg):

```bat
REM 1) Короткий путь без глубокой вложенности
mkdir C:\jazz-scribe
REM распаковать содержимое zip сюда (не в "Документы\...длинное...")

cd /d C:\jazz-scribe
jazz-scribe.cmd --version
jazz-scribe.cmd --self-check
REM Ожидание: PASS; строки asr-whisper, asr-gigaam, numpy=1.x, onnxruntime=, ctranslate2=, torch=
REM WARN ffmpeg / chromium — допустимы до первого live (chromium ставится при join)

jazz-scribe.cmd doctor
REM ffmpeg = warn OK; extras whisper+gigaam = ok

jazz-scribe.cmd selftest --mode offline --perfect-hyp --asr mock --corpus smoke_ru

REM 2) Кириллица в пути (отдельная копия, не обязательно для лайва)
mkdir "C:\Тест Jazz\scribe demo"
REM распаковать туда и снова --self-check → должна быть строка про кириллицу OK

REM 3) Перед комнатой (нужны секреты в .env / env)
jazz-scribe.cmd --fetch-models --profile balanced
jazz-scribe.cmd preflight --url <URL_комнаты>
jazz-scribe.cmd live --asr auto --asr-profile balanced
```

**Контроль WinError 2:** в логе live/selftest не должно быть `FileNotFoundError` / `WinError 2` на `ffmpeg`/`sox`. Если есть — zip **без** фикса #117 (пересоберите с tip main).

**Не ставить вручную** `pip install numpy` без pin: только `numpy>=1.26,<2`.

## Не покрыто без Windows / Release dry-run

- Реальный import/DLL load `python.exe` + torch/onnx из zip
- Chromium first-run / AV quarantine
- Live join в SaluteJazz и selftest `--mode live`
- Authenticode (не делается; soft SHA256 only)

Рекомендация: Actions → **Release** → `workflow_dispatch` `dry_run=true`, `candidate_label=0.1.22-candidate` (или актуальный), скачать artifact и прогнать шаги выше. Тег/`v*` не создавать без отдельного решения.
