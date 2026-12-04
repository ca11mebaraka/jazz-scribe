# Spike 4. Упаковка jazz-scribe без прав администратора (Windows 10/11)

Дата: 2026-12-04.  
Статус: **proposed** (веха M1).  
Связанный ADR: [`docs/adr/0004-windows-portable-packaging.md`](../adr/0004-windows-portable-packaging.md).  
Контекст: жёсткое ограничение продукта — запуск из одной распаковываемой папки без elevation, служб, драйверов, правок системного `PATH` и `HKLM`. Связанный spike подключения: SaluteJazz Web SDK в браузерном/Electron-контексте с передачей PCM в локальный ASR/LLM-процесс.

## 1. Краткий вывод (рекомендация)

**Рекомендуемый состав портативного zip («layout A»):**

| Слой | Выбор | Почему |
|---|---|---|
| ASR / LLM / оркестрация | **Python embeddable** (amd64) + vendor wheels в `runtime/python/` | Нативные колёса (CTranslate2 / faster-whisper, numpy, onnxruntime и т.п.) проще ставить и обновлять, чем вмораживать в один PyInstaller/Nuitka exe; без system install и без `PATH`. |
| Web SDK / WebRTC | **Portable Node** + **bundled Chromium** (Playwright browser cache *или* portable Electron) в `runtime/node/` / `runtime/browser/` | SDK требует полноценный browser/renderer; Node-мост к Python (stdio/WebSocket) уже подразумевается архитектурой. |
| Запуск | **`jazz-scribe.cmd`** (и опциональный `.ps1` без bypass) | `.cmd` не зависит от `ExecutionPolicy`; пользователь кликает или вызывает из cmd. |
| Модели | Скачивание в **`%APPDIR%\models\`** при первом запуске / `jazz-scribe.cmd --fetch-models` | Веса не в git и не в slim-артефакте CI; кэш локальный, переносимый вместе с папкой. |
| Браузер-запасной | **Edge channel** (`msedge`) как opt-in | Меньше размер zip, но зависимость от системного Edge и его политики обновлений; не default. |

**Не рекомендовать как default M5:** одиночный PyInstaller/Nuitka fat-binary для всего пайплайна; MSI/Inno/NSIS с elevation; WinGet/Chocolatey system scope; службы; правки HKLM / machine PATH.

**Вопрос заказчику (блокирует принятие ADR):** допустимы ли портативные Python и Node (и Chromium/Electron) **в каталоге пользователя / рядом с приложением**, без системной установки?

## 2. Жёсткие ограничения (Acceptance envelope)

Допустимо:

- Zip / 7z / self-extracting **без** UAC prompt.
- Распаковка в `%USERPROFILE%\Apps\jazz-scribe\`, `%LOCALAPPDATA%\jazz-scribe\`, или любой user-writable путь.
- User-scope env только на время сессии процесса (`set` в `.cmd`), не machine env.
- Запись в `%APPDATA%` / `%LOCALAPPDATA%` / рядом с app (config, logs, models, meetings).
- HKCU только если действительно нужно (предпочтительно файлы конфигурации; избегать registry).

Запрещено / out of scope:

- Installer, требующий «Запуск от имени администратора».
- Windows Service, scheduled task с SYSTEM, драйверы, WinFsp/FUSE как обязательная зависимость.
- Правки system `PATH`, `HKLM`, Program Files (без прав — и так недоступно).
- Требование ослабить `ExecutionPolicy` глобально (`Set-ExecutionPolicy Unrestricted` / Bypass на machine).

## 3. Сравнение рантаймов: Python embeddable vs PyInstaller/Nuitka vs portable Node

### 3.1 Python embeddable package (рекомендуется для ASR/LLM)

**Что это:** официальный `python-X.Y.Z-embed-amd64.zip` с python.org — минимальный интерпретатор без installer.

| Плюсы | Минусы |
|---|---|
| Нет admin; всё в одной папке | Нужна ручная настройка `python3XX._pth` (`import site`) и bootstrap `pip` / vendor wheels |
| Прозрачные нативные `.pyd`/DLL рядом с app | CPython docs формально не позиционируют embed как «portable pip env» — нужен наш bootstrap-скрипт в CI |
| Легко менять версию модели / deps без пересборки всего exe | Размер runtime + wheels заметный (сотни МБ с ctranslate2) |
| Хорошо стыкуется с CPU ASR (faster-whisper wheels) | Antivirus иногда флажит «голый» python.exe + много DLL из user folder |

**Bootstrap (CI / release job, не на машине пользователя с pip-доступом в интернет обязательно):**

1. Скачать embed zip → `runtime/python/`.
2. Включить `import site` в `python3XX._pth`; добавить пути `Lib\site-packages`, `.`.
3. Установить зависимости из **зафиксированного** `requirements.lock` / wheels-кэша (`pip install --no-index --find-links=wheels …` в образе сборки).
4. Положить app code в `app/` или как zipimport; entry: `runtime\python\python.exe -m jazz_scribe …`.

Пользователь **не** обязан иметь pip/сеть для обычного запуска, если wheels уже vendor’нуты. Сеть нужна только для скачивания **моделей** (см. §5).

### 3.2 PyInstaller / Nuitka (альтернатива / opt-in later)

| | PyInstaller | Nuitka |
|---|---|---|
| Идея | one-folder / one-file bundle CPython + deps | компиляция в native |
| Плюсы | привычный UX «одна папка»; скрывает исходники лучше | потенциально быстрее cold start |
| Минусы | хрупкость с ctranslate2/CUDA stubs, onnx, torch; долгая отладка hooks; one-file = распаковка в TEMP (медленнее, AV) | сложный build, длинный CI, те же native edge cases |
| Admin | не нужен при zip-раздаче | не нужен |
| Вердикт M1 | **запасной путь**, если embed+wheels окажется неприемлем для AV/IT | **не default** до стабилизации ASR deps |

Рекомендация: держать **исходный layout на embeddable**; при необходимости M4/M5 добавить optional PyInstaller one-folder job, не заменяя основной артефакт.

### 3.3 Portable Node (рекомендуется для SDK-моста)

| Плюсы | Минусы |
|---|---|
| Официальные Node win-x64 zip без installer | Нужен отдельно browser/Electron для WebRTC SDK |
| `@salutejs/jazz-sdk-web` / electron-обёртки ставятся в локальный `node_modules` | Дублирование рантаймов (Node + Python) → больший zip |
| Удобный stdio/WebSocket bridge к Python | Два процесса → нужен supervisor в `.cmd` |

**Electron portable:** если выбран `@salutejs/jazz-sdk-electron`, имеет смысл **Electron portable build** вместо «Node + внешний Chromium» — один GUI/renderer процесс, SDK в renderer, bridge в main → Python. Размер ~150–200+ МБ, но UX ближе к «приложению».

**Вердикт:** для M1/M2 прототипа — **portable Node + bundled Chromium** (проще итерировать). Для M5 релиза рассмотреть **Electron portable** как UX-улучшение при том же no-admin контракте.

### 3.4 Сводная матрица

| Критерий | Embed Python + portable Node + Chromium | PyInstaller fat Python + Edge channel | Electron portable + embed Python |
|---|---|---|---|
| Без admin | Да | Да | Да |
| SDK WebRTC | Да (bundled browser) | Да, если Edge ок | Да (встроено) |
| ASR native wheels | Лучше всего | Хуже (hooks) | Лучше всего |
| Размер zip (без моделей) | Средний–большой | Средний | Большой |
| Обновление deps | Замена runtime/wheels | Полная пересборка | Пересборка Electron + wheels |
| ExecutionPolicy | `.cmd` ok | `.cmd` ok | `.cmd` / `.exe` ok |
| Рекомендация | **Default** | Fallback / slim experiment | Кандидат M5 UX |

## 4. Edge channel vs bundled Chromium

| Вариант | Размер | Зависимости | Риск | Когда |
|---|---|---|---|---|
| **Bundled Chromium** (Playwright `chromium` в `runtime/browser`, или Electron) | +150–300 МБ | Нет внешней | Контролируемая версия WebRTC; воспроизводимые баги | **Default** |
| **Edge channel** (`msedge` уже на Win10/11) | ~0 в zip | Системный Edge, политики предприятия, версия | Enterprise lock-down / outdated Edge / отключённый WebRTC | Opt-in флаг `--browser edge` |
| System Chrome channel | ~0 | Chrome может отсутствовать | То же + не гарантирован на «чистой» учёте | Не опираться |

**Проверка:** на clean Windows 11 Home VM без Chrome, с Edge по умолчанию — Edge channel может пройти; на LTSC/корпоративных образах Edge может быть урезан. Bundled Chromium снимает этот класс сюрпризов.

Headless vs headed: для WebRTC в SaluteJazz предпочтителен **headed** или virtual display; чисто headless иногда ломает media. Portable layout должен уметь окно (можно минимизировать). Fake devices / mute mic — через флаги Chromium, без драйверов.

## 5. Стратегия загрузки моделей

Принципы:

1. **Не класть веса в git** (уже в `.gitignore`: `models/`, `*.gguf`, `*.bin`, …).
2. **Не раздувать CI artifact** полным набором моделей — slim runtime zip отдельно от model pack.
3. Модели живут в **локальном каталоге приложения**: `%APPDIR%\models\<family>\<revision>\` (или `%LOCALAPPDATA%\jazz-scribe\models\` с symlink/junction-документацией; предпочтительно рядом с app для истинной portable-папки на USB).
4. Манифест `models/manifest.json` (имя, URL, sha256, размер, min-app-version).
5. Команды:
   - `jazz-scribe.cmd --fetch-models` — скачать default профиль (`fast` / `quality`);
   - `jazz-scribe.cmd --fetch-models --profile quality`;
   - при старте: если модели нет — понятная ошибка с командой fetch (или интерактивный prompt в `.cmd`).
6. Кэш: resume (HTTP Range), проверка sha256, атомарная замена (`*.partial` → rename).
7. Офлайн-режим: админ IT может положить model pack zip вручную в `models\` — documented в runbook.
8. LLM локальные веса (gguf и т.п.) — тот же механизм; облачные провайдеры моделей не качают.

Разделение артефактов релиза:

```
jazz-scribe-<ver>-win-x64.zip          # runtime + app + scripts (~0.3–0.8 GB)
jazz-scribe-models-fast-<ver>.zip      # optional offline pack
jazz-scribe-models-quality-<ver>.zip
```

## 6. Форма артефакта CI (`windows-latest`)

### 6.1 Job shape (предложение)

```text
jobs:
  package-windows:
    runs-on: windows-latest
    steps:
      - checkout
      - cache wheels / node
      - bootstrap embed Python → runtime/python
      - pip install --no-index from wheels cache → site-packages
      - setup portable Node → runtime/node
      - npm ci --omit=dev in bridge/
      - (optional) npx playwright install chromium → runtime/browser
      - copy app, jazz-scribe.cmd, LICENSE, README-portable.md
      - smoke: jazz-scribe.cmd --help / --self-check (no meeting)
      - compress → jazz-scribe-<ver>-win-x64.zip
      - upload-artifact (retention short) + release attach on tag
```

### 6.2 Содержимое zip (целевой layout)

```text
jazz-scribe/
  jazz-scribe.cmd                 # primary launcher
  jazz-scribe.ps1                 # optional; no Bypass required if signed/unblocked
  README.txt                      # 5-step quick start (RU)
  LICENSE
  app/                            # Python package / config examples
  bridge/                         # Node SDK host (or electron dist)
  runtime/
    python/                       # embeddable + site-packages
    node/                         # portable node
    browser/                      # chromium (if not Electron)
  models/                         # empty + manifest.json (weights downloaded later)
  meetings/                       # created on first run (or under %LOCALAPPDATA%)
```

### 6.3 Launcher `.cmd` (контракт)

- `cd /d "%~dp0"` — всегда относительно папки приложения.
- `set "PATH=%~dp0runtime\python;%~dp0runtime\node;%PATH%"` — **только** process/session, не machine.
- `set "JAZZ_SCRIBE_HOME=%~dp0"`.
- Старт bridge (если нужен) в фоне, затем Python; trap на exit для kill child.
- Код выхода пробрасывается; логи в `logs\`.
- **Не** вызывать `powershell -ExecutionPolicy Bypass` как обязательный путь.

`.ps1` допустим для продвинутых пользователей; документация подчёркивает `.cmd` как основной.

### 6.4 Подпись и SmartScreen

Без code signing Windows SmartScreen будет предупреждать на скачанных `.cmd`/`.exe`. Это **не** требует admin, но портит UX. Зафиксировать как follow-up M5: Authenticode (если заказчик даст сертификат) или корпоративная раздача внутри периметра.

## 7. Чеклист проверки на чистой учётной записи

Цель: non-admin local user на чистом Win10 и Win11 (VM), без Dev mode, без заранее установленного Python/Node/Git.

### Подготовка

- [ ] Учётная запись **без** членства в Administrators (или standard user).
- [ ] Нет Python / Node / Git в machine PATH.
- [ ] `ExecutionPolicy` = `Restricted` (проверка: `Get-ExecutionPolicy -List`).
- [ ] Запись в Program Files запрещена (ожидаемо).

### Установка

- [ ] Скопировать/скачать zip в `%USERPROFILE%\jazz-scribe\` (или Downloads → extract).
- [ ] Распаковка **без** UAC.
- [ ] Нет запроса elevation при первом запуске `jazz-scribe.cmd`.

### Запуск

- [ ] Двойной клик / `jazz-scribe.cmd --self-check` завершается 0.
- [ ] `--fetch-models` пишет в `models\` и проходит sha256.
- [ ] Повторный запуск offline (без сети) работает, если модели уже на месте.
- [ ] Создание `meetings\<id>\` и запись файлов без admin.
- [ ] `.ps1` либо не требуется, либо работает при `RemoteSigned`/`Restricted` через явный `powershell -File` **без** Bypass (или документирован как optional).

### Негативные проверки

- [ ] Процесс **не** пишет в `HKLM`.
- [ ] **Не** создаётся Windows Service.
- [ ] **Не** меняется machine PATH (сравнить до/после).
- [ ] Antivirus false positive: зафиксировать продукт/версию Defender; эскалировать при block.

### Платформы

- [ ] Windows 11 (актуальный) amd64.
- [ ] Windows 10 22H2 amd64.
- [ ] (Опционально) корпоративный образ с AppLocker — отдельный риск-репорт.

## 8. Риски и открытые вопросы

| Риск | Влияние | Митигация |
|---|---|---|
| Заказчик запрещает любой runtime в профиле | Блок упаковки | Уточнить сейчас; иначе только «принеси свой Python» (хуже UX) |
| AV / SmartScreen на python.exe + DLL | Ложные срабатывания | Vendor known-good wheels; code signing; one-folder PyInstaller later |
| Playwright/Chromium download в CI хрупкий | Красный package job | Pin browser revision; cache; mirror |
| Два рантайма → сложный supervisor | Зомби-процессы | `.cmd` + явный PID file; later tiny native/Go supervisor |
| Edge-only корпоративные ПК | Нет bundled browser | Opt-in Edge + документировать |
| Модели > лимита GitHub Release | Не влезает | Внешний blob storage / manual model pack |

## 9. Решение для ADR (proposed)

Принять **портативный dual-runtime layout**: Python embeddable (ASR/LLM) + portable Node с bundled Chromium (или Electron в M5) + `.cmd` launcher + models в app dir. PyInstaller/Nuitka и Edge channel — запасные опции, не default.

**Статус ADR-0004:** `proposed` до ответа заказчика на вопрос о допустимости portable Python/Node/браузера в user profile.

## 10. Источники и ориентиры

1. [Python Windows embeddable package](https://docs.python.org/3/using/windows.html#windows-embeddable-package)
2. Node.js win-x64 binary zip (nodejs.org dist) — без installer.
3. Playwright browser download / executable path override (user-local cache).
4. Electron portable / unpacked dist на Windows.
5. SaluteJazz Web / Electron SDK (см. spike подключения) — нужен browser/renderer context.
6. Продуктовые ограничения: `docs/team-kickoff-prompt.md` §2, §3.4, §6 M5.
7. Смежный research: internal spike SaluteJazz (Web SDK → PCM → Python).
