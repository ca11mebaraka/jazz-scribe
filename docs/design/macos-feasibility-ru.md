# Оценка поддержки macOS (Apple Silicon) для jazz-scribe

Дата: 2026-12-10 (Europe/Moscow).  
Статус: **design / feasibility** (только документ; кода и релиза нет).  
Репозиторий: `ca11mebaraka/jazz-scribe` (публичный).  
База: `main` @ v0.1.33.  
Связь: трекер Project SAV-123 / задача #22; RTF-бюджет в коде и issue [#59](https://github.com/ca11mebaraka/jazz-scribe/issues/59); ADR-0004 (Windows portable); `requirements/portable-freeze-0.1.31.txt`.

**Правила честности:** выдуманных замеров нет. Всё, что не измерено на реальном Mac / `macos-*` runner, помечено «оценка по источнику» или «не проверено». Этот агент работал на Linux CI-хосте без Apple Silicon.

---

## Краткий вердикт

**Рекомендация: go с ограничениями.**

| Ограничение стартового объёма | Почему |
|-------------------------------|--------|
| Dev/source install на Apple Silicon (venv + Node + Playwright Chromium), не полный portable `.app` как у Windows zip | Windows-конвейер (`package-windows.ps1`, logic/full, PowerShell updater) заточен под win-x64; перенос = отдельный продукт |
| ASR offline / live с профилем, укладывающимся в RTF; **не** фиксировать MPS/CoreML как default | Колёса для faster-whisper стека на arm64 есть; RTF на M-серии **не измерен** нами |
| GigaAM — кандидат через PyPI `torch`/`torchaudio` arm64 + `onnxruntime` universal2, но **нужен smoke на Mac** | Пины gigaam жёсткие; import/RTF на arm64 не проверены |
| Без автообновления на старте (без порта `update-jazz-scribe.ps1`) | ~2.5k строк PS + fingerprint/logic-chain; bash-порт — неделя+ |
| Подпись/notarization — опционально для внутреннего/семейного; для «без правого клика» — Apple Developer Program | Gatekeeper блокирует неподписанное ПО с интернета |

**Не go сейчас:** паритет Windows portable (логика+рантайм zip, logic-канал, fingerprint-гейт O4) на macOS как первый шаг.

---

## 1. ASR: faster-whisper, GigaAM, SOVA, RTF

### 1.1. Бюджет RTF в репозитории

| Факт | Источник | Вывод |
|------|----------|-------|
| Preflight WARN при probe RTF **> 0.7** (`_RTF_WARN = 0.7`) | `src/jazz_scribe/preflight.py` | Продуктовый порог «ещё ок для live» — 0.7, не 1.0 |
| При RTF≈1 и 3 спикерах очередь → overflow/deferred | `docs/verification/qa-weak-machine-gigaam-2026-12-06-ru.md` | Эффективная нагрузка ≈ RTF×N |
| Issue [#59](https://github.com/ca11mebaraka/jazz-scribe/issues/59): live v0.1.8 на Windows (Ryzen 7 3700X), RTF~4.8 на 2s chunk | GitHub issue (open) | Исторический инцидент лагa; не macOS-бенч |
| Замеры GigaAM/FW в репо — Linux/Windows | `docs/research/asr-cpu.md`, `docs/verification/*` | **Нет** наших RTF на Apple Silicon |

### 1.2. Колёса PyPI (portable-freeze 0.1.31) под macOS arm64

Проверка: `GET https://pypi.org/pypi/<pkg>/<ver>/json` (2026-12-10, агент Linux). Учтены и `*arm64*`, и `*universal2*` (universal2 ставится на Apple Silicon).

| Пакет (freeze) | arm64 / universal2 на PyPI | Комментарий |
|----------------|----------------------------|-------------|
| `ctranslate2==4.9.2` | **да** (`macosx_11_0_arm64`, cp311–cp314) | [Installation](https://opennmt.net/CTranslate2/installation.html); OS включает macOS ARM64 |
| `faster-whisper==1.2.1` | pure-Python (wheels не нужны) | Тянет ctranslate2 |
| `av==19.0.2` | **да** (`macosx_14_0_arm64`) | Есть cp312-abi3 |
| `numpy==1.26.4` | **да** | |
| `sentencepiece==0.2.0` | **да** | |
| `tokenizers==0.23.3` | **да** (abi3) | |
| `hf_xet==1.8.0` | **да** (abi3 + cp314t) | |
| `onnxruntime==1.17.3` | **да** через **universal2** (`macosx_11_0_universal2`) | Отдельного `arm64` в имени файла нет; universal2 достаточен |
| `onnx==1.17.0` | **да** через **universal2** | То же |
| `torch==2.5.1+cpu` / `torchaudio==2.5.1+cpu` | Windows CPU index (`+cpu`) **не** для macOS | На Mac — обычные `torch==2.5.1` / `torchaudio==2.5.1` с PyPI (**есть** `macosx_11_0_arm64`) |

**Вывод:** стек faster-whisper (CT2 + av + …) **устанавливаем по метаданным PyPI** на arm64. GigaAM-стек требует **отдельного** macOS pin (не копировать `+cpu` с Windows). Импорт/инференс на реальном Mac **не проверены**.

### 1.3. CPU / CoreML / MPS (оценка по источнику)

| Утверждение | Источник | Оговорка |
|-------------|----------|----------|
| CT2 4.9.x: experimental **MPS** на Apple Silicon; `device="mps"`; `auto` → CPU | [Hardware support](https://opennmt.net/CTranslate2/hardware_support.html), [PyPI ctranslate2](https://pypi.org/project/ctranslate2/) | jazz-scribe `AsrConfig.device` default = `"cpu"` |
| Исторически maintainer FW: «не использует M1 GPU» (2023) | [faster-whisper#325](https://github.com/guillaumekln/faster-whisper/issues/325) | До появления MPS в CT2 4.9; актуальность default-пути — CPU |
| Community: M2 Air, `gb1.wav` ~198.7 s; FW int8 large-v2 ~113 s → RTF≈0.57; whisper.cpp ANE ~51 s → RTF≈0.26 | [FW discussion #368](https://github.com/SYSTRAN/faster-whisper/discussions/368) (neurostar) | **Чужой** замер, 2023, другая версия стека |
| MacBook Air M3 16 GB: FW large-v2 RTF **0.812**; whisper.cpp RTF **0.136** | [VI4IO lab report 2026](https://hps.vi4io.org/_media/research/labs/2026/2026-02-deepak_budha-performance_benchmarking_and_evaluation_of_open_source_asr_frameworks_for_real_time_transcription-report.pdf) | **Чужой** бенч; модель large-v2 ≠ наши RU-профили (GigaAM / turbo) |
| whisper.cpp Metal / CoreML | [whisper.cpp#1270](https://github.com/ggerganov/whisper.cpp/pull/1270) | Альтернатива **только анализ**; выбор не фиксируем |

**Вывод по бюджету 0.7:** по чужим бенчам FW CPU на M2/M3 для *small/medium* с запасом уложился бы; для *large* — на грани. **Наш** preflight-probe на Apple Silicon не гонялся → нельзя утверждать соответствие для GigaAM `v2_rnnt` / FW turbo из текущих профилей.

### 1.4. GigaAM и SOVA

| Факт | Источник | Вывод |
|------|----------|-------|
| RU primary: `gigaam` (torch + onnx + onnxruntime) | `pyproject.toml` extras `asr-gigaam`; `src/jazz_scribe/asr/gigaam_engine.py` | Зависит от torch/onnxruntime |
| gigaam 0.1.0 pins: `torch<=2.5.1`, `torchaudio<=2.5.1`, `onnx==1.17.0`, `onnxruntime==1.17.3` | PyPI `requires_dist` | Совместимо с universal2 ORT 1.17.3 на paper |
| SOVA RuDevices — **корпус** (`bond005/sova_rudevices`), не движок | `src/jazz_scribe/selftest/external_corpora.py` | Платформонезависим; «живёт» везде, где есть HF + диск |
| Eval SOVA гоняется поверх GigaAM/FW | `docs/verification/sova-asr-hillclimb-2026-12-05/` | На Mac упрётся в работоспособность движка |

**Альтернативы (анализ, без фиксации выбора):** whisper.cpp / CoreML-whisper (лучше Metal/ANE по чужим цифрам); облачный ASR (вне локальной модели продукта). Для macOS MVP логичнее **не** менять движок, а подтвердить FW+GigaAM CPU/MPS smoke.

---

## 2. Bridge / SaluteJazz SDK / Playwright

| Факт | Источник | Вывод |
|------|----------|-------|
| Bridge: Node ≥20, `@salutejs/jazz-sdk-web`, `playwright-core` | `bridge/package.json` | SDK — браузерный; нужен Chromium |
| Launch: unmute audio (`ignoreDefaultArgs: --mute-audio`), `--disable-web-security`, fake UI for media | `bridge/src/browser_launch.mjs` | Критично для PCM; macOS-специфика кодеков **не** задокументирована у нас |
| Portable ищет `runtime/node/node.exe` | `src/jazz_scribe/live.py` `resolve_live_paths` | На macOS сломается без правки (`node` без `.exe`) |
| Chromium: ищет `chrome.exe` / `chrome`; install через playwright CLI | `ensure_chromium`, `self_check.py` | Playwright ставит mac-arm64 Chromium; путь маркера другой → нужна адаптация |
| Playwright кэш по умолчанию: `~/Library/Caches/ms-playwright` | [Playwright Browsers](https://playwright.dev/docs/browsers) | Product кладёт в `runtime/browser` через `PLAYWRIGHT_BROWSERS_PATH` — ок и на Mac |
| esbuild: dual_join уже знает `darwin-arm64` | `src/jazz_scribe/selftest/dual_join.py` | Частичная готовность |
| Headless Chromium + WebRTC + кодеки на macOS | — | **Не проверено** (нет Mac / не гоняли macos runner) |
| Sandbox TCC: микрофон для **локального** getUserMedia | Apple TCC; bridge использует `--use-fake-ui-for-media-stream` | Основной аудиопоток — **удалённые** WebRTC tracks; локальный mic не обязателен для scribe-бота. Если SDK всё же дергает devices — TCC атрибутируется **Chromium**/Terminal, не python CLI |

**Вывод:** bridge/SDK **архитектурно** кроссплатформенны; блокеры — Windows-пути (`node.exe`, `chrome.exe`, cmd-подсказки) и отсутствие live-smoke на Mac. Кодеки/sandbox — открытый риск до замера.

---

## 3. Упаковка и updater

| Факт | Источник | Вывод |
|------|----------|-------|
| Продукт = Windows portable (ADR-0004) | `docs/adr/0004-windows-portable-packaging.md` | macOS — новый канал артефакта |
| Сборка: `scripts/package-windows.ps1` (~660 строк), Python embed amd64 + Node win-x64 | скрипт + CI | Нет macOS packager |
| Updater: `update-jazz-scribe.ps1` (~2574 строки), asset regex `*-win-x64(.zip\|-logic.zip)` | `scripts/update-jazz-scribe.ps1` | Порт на bash/zsh = переписать логику каналов, SHA, chain, zip-bomb |
| Fingerprint: `runtime_fingerprint.py` (кроссплатформенный алгоритм) + twin `.ps1` | `scripts/runtime_fingerprint.py` | Python-часть **переиспользуема**; PS — нет |
| Варианты macOS-дистрибуции | оценка | **A.** zip + shell launcher (ближе к Windows mental model); **B.** `.app` bundle (лучше для TCC/Gatekeeper); **C.** Homebrew cask/formula (удобство, но поддержка tap) |
| Трудоёмкость порта updater+fingerprint gate | оценка по объёму PS | **Неделя+** до паритета logic/full; **день** — тонкий `install.sh` без logic-chain |

**Рекомендация по упаковке (MVP):** zip + `jazz-scribe.sh` (или `make install` в venv), без logic-канала. `.app` — если нужен стабильный Bundle ID для TCC/notarization. Brew — после стабильного zip.

### 3.1. Микрофон (TCC) для CLI

| Факт | Источник | Вывод |
|------|----------|-------|
| Для bare CLI права mic часто атрибутируются Terminal | типичное поведение TCC (обзор сообщества) | Для jazz-scribe primary path — Chromium WebRTC |
| Notarized `.app` + entitlement `com.apple.security.device.audio-input` | [Apple notarization](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution); hardened runtime | Нужно, если сами пишем с mic / хотим «свой» prompt |
| Hardened runtime без entitlement → silent deny | документация/практика notarized apps | Не включать hardened runtime «просто так» без entitlements |

---

## 4. Подпись и Gatekeeper

| Факт | Источник | Вывод |
|------|----------|-------|
| Apple Developer Program: **$99 / год** | [Apple Developer Programs](https://developer.apple.com/programs/) | Нужен для Developer ID + notarization |
| Notarization обязательна для широкой раздачи Developer ID-ПО (macOS 10.15+) | [Notarizing macOS software](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution) | Без неё — предупреждение Gatekeeper |
| Внутреннее / семейное использование | практика Gatekeeper | Достаточно: скачать → **ПКМ → Открыть** один раз; или собирать из исходников (`git` + venv) — Gatekeeper не бьёт так же, как unsigned download |
| Бесплатный Apple ID / Personal Team | [Compare memberships](https://developer.apple.com/support/compare-memberships/) | Не даёт Mac software notarization |

**Вывод по безопасности:** для семейного Mac — **можно без $99** (source install или right-click). Для «как Windows zip с интернета без сюрпризов» — **нужны** Developer ID + notarization ($99/год) и, желательно, `.app`.

---

## 5. Совместимость данных / пути

| Факт | Источник | Вывод |
|------|----------|-------|
| `resolve_app_home`: `JAZZ_SCRIBE_HOME` → иначе `LOCALAPPDATA/jazz-scribe` → иначе `XDG_DATA_HOME` → иначе `~/.local/share/jazz-scribe` | `src/jazz_scribe/paths.py` | **Нет** `~/Library/Application Support/jazz-scribe` |
| Meetings/models/logs под app home | `live.py` `LivePaths` | Структура каталогов переносима |
| Глоссарий: `~/.config` / XDG | `asr/glossary_resolve.py` | Unix-стиль, не Application Support |
| Миграция с Windows | — | Ручной копирование `meetings/`, `models/`, `.env`; путей `%LOCALAPPDATA%` на Mac нет |

**Вывод:** для macOS-native UX добавить ветку `darwin` → `~/Library/Application Support/jazz-scribe` (с сохранением override `JAZZ_SCRIBE_HOME`). Пока XDG/`~/.local/share` уже даёт рабочий non-Windows путь. Миграция Windows→Mac — документ + копирование, не автомагия.

Частичная darwin-готовность в коде: RSS в `runtime_memory.py` / selftest offline; dual_join esbuild platforms.

---

## 6. CI: GitHub macOS arm64 runners

| Факт | Источник | Вывод |
|------|----------|-------|
| Текущий CI: **только** `windows-latest` | `.github/workflows/ci.yml` | macOS job отсутствует |
| Стандартные arm64 runners: `macos-latest` / `macos-15` / `macos-26` — **3-core M1, 7 GB RAM, 14 GB SSD** | [GitHub-hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) | Хватает для pytest + pip install ASR; тяжёлый torch+GigaAM smoke — впритык по RAM |
| Label `macos-14`: в актуальном README runner-images акцент на 15/26; 14 — legacy | [actions/runner-images README](https://github.com/actions/runner-images/blob/main/README.md) | Для нового job предпочтительны `macos-15` или `macos-latest` |
| Публичный репозиторий: standard hosted runners **бесплатны и безлимитны** | та же docs («free and unlimited on public repositories») | Стоимость минут **не блокер** для `ca11mebaraka/jazz-scribe` |
| Приватный: macOS ≈ **$0.062 / мин** (~10× Linux) | [Actions runner pricing](https://docs.github.com/en/billing/reference/actions-runner-pricing) | Имеет значение только если репо станет private |
| Ограничения arm64 macOS: нет nested virt; community actions могут не работать | docs GitHub | Избегать Docker-in-Docker на Mac runner |
| Замер на macos runner в этом PR | задание | **Не делали** (workflow_dispatch у воркеров 403; новый workflow в PR не добавляем) |

**Предложение владельцу:** отдельным поручением — одноразовый job `macos-15` (pytest без полного portable zip) + `pip install` ASR smoke + RTF probe; не в этом PR.

---

## 7. Таблица трудоёмкости

Оценки **по объёму кода и зависимости**, не в календарных «днях команды» как дедлайн. «День / неделя» — порядок величины для одного инженера, знакомого с репо.

| Работа | Порядок | Класс |
|--------|---------|--------|
| Документ feasibility (этот) | — | сделано |
| Правки путей: `node`/`chrome`, `resolve_app_home` darwin, RU-ошибки без `cmd` | **день** | день |
| Dev install runbook: venv + bridge npm + Playwright chromium arm64 | **день** | день |
| Unit/bridge тесты на `macos-15` (без live room) | **день** | день |
| ASR smoke: import FW+GigaAM + preflight RTF probe на Mac | **день** (после доступа к Mac/runner) | день / ждёт железо |
| Live smoke SaluteJazz (реальная комната) на Mac | **день+** | ждёт секреты + Mac |
| Zip + shell launcher (без logic/updater) | **неделя** (сборка Node/Python arm64 layout) | неделя |
| Порт `update-jazz-scribe` + logic/fingerprint parity | **неделя+** | неделя / блокер паритета |
| `.app` + entitlements + notarization pipeline | **неделя** | неделя |
| Паритет Windows CI package smoke на macOS | **неделя+** | блокер «как Windows» |
| Замена ASR на whisper.cpp/CoreML | **неделя+** (новый движок + evals) | не делать в MVP |
| Реальный RTF/WER на Apple Silicon под наши профили | **блокер решения go без оговорок** | **блокер данных** (нет Mac-замеров) |
| Подтверждение WebRTC PCM в headless Chromium на macOS | **блокер live** | **блокер** до smoke |

---

## 8. Рекомендация (развёрнуто)

### Go с ограничениями — да

1. **Цель MVP:** разработчик/оператор на Apple Silicon запускает из исходников: Python 3.11+, `pip install -e ".[asr]"`, Node 22, `bridge` deps, Playwright Chromium, `JAZZ_SCRIBE_HOME`, offline selftest / live при наличии SDK key.  
2. **Не цель MVP:** macOS twin Windows portable (full/logic zip, PowerShell updater, O4 fingerprint релизы).  
3. **ASR:** оставить FW + GigaAM; default CPU; MPS — только после замера. Альтернативы (whisper.cpp) держать в бэклоге.  
4. **Автообновление:** не портировать на старте; обновление = `git pull` / новый zip вручную.  
5. **Подпись:** для семьи — source или right-click; $99 — когда появится публичная бинарная раздача.  
6. **Windows-конвейер не трогать** (как в задании).

### Когда был бы no-go

- Если требование — «с первого дня тот же UX, что Windows zip + logic updates + notarized .app» без доступа к Mac для приёмки.  
- Если обязателен GigaAM-only и выяснится (замером), что torch/ORT на arm64 не встают или RTF≫0.7 при N≥3 — тогда пересмотр движка или «только record».

---

## 9. Открытые вопросы владельцу

1. **Есть ли физический Mac (M1/M2/M3/M4) для приёмки?** Без него все RTF/live — гипотезы.  
2. **Разрешить ли одноразовый CI job на `macos-15`** (pytest + ASR import/RTF probe) отдельным PR / вручную владельцем? (воркеры не делают `workflow_dispatch`).  
3. **Целевой UX:** только source/dev, zip+shell, или сразу notarized `.app`?  
4. **Нужен ли Apple Developer Program ($99/год)** сейчас, или хватит семейного right-click / git?  
5. **Каталог данных:** принять `~/Library/Application Support/jazz-scribe` или оставить XDG/`~/.local/share` + `JAZZ_SCRIBE_HOME`?  
6. **GigaAM обязателен на Mac** или допустим fallback FW-only при проблемах с torch?  
7. **Live headless vs headed** на Mac: допустим ли headed Chromium при сбоях headless WebRTC?  
8. **Приоритет vs Windows:** macOS — parallel track или только после стабилизации logic-канала на Windows?

---

## 10. Что НЕ удалось проверить

1. Установка и `import` ctranslate2 / faster-whisper / gigaam / torch на реальном Apple Silicon.  
2. Любой RTF/RSS замер jazz-scribe preflight/selftest на Mac или `macos-*` runner.  
3. Live join SaluteJazz + PCM через Playwright Chromium на macOS (кодеки, sandbox, DNS).  
4. Поведение Gatekeeper на наших артефактах (артефактов нет).  
5. Notarytool / stapling end-to-end.  
6. Фактическая совместимость `onnxruntime` 1.17.3 universal2 + gigaam модели на arm64 (только наличие wheel на PyPI).  
7. CT2 `device="mps"` через наш `faster_whisper_engine` (API есть в CT2; проводка в продукте — нет).  
8. Лимиты очереди macOS runners в момент пика (docs предупреждают о задержках старта).

---

## 11. Доказательства и ссылки (сводка)

- Код: `paths.py`, `preflight.py` (`_RTF_WARN`), `live.py`, `bridge/package.json`, `browser_launch.mjs`, `package-windows.ps1`, `update-jazz-scribe.ps1`, `runtime_fingerprint.py`, `portable-freeze-0.1.31.txt`, `ci.yml`.  
- Issues: [#59](https://github.com/ca11mebaraka/jazz-scribe/issues/59) (RTF lag Windows).  
- PyPI JSON API (2026-12-10): ctranslate2 4.9.2, onnxruntime 1.17.3, onnx 1.17.0, torch/torchaudio 2.5.1, av 19.0.2, gigaam 0.1.0 metadata.  
- Docs: [CT2 install/hardware](https://opennmt.net/CTranslate2/installation.html), [Playwright browsers](https://playwright.dev/docs/browsers), [GitHub runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners), [Actions pricing](https://docs.github.com/en/billing/reference/actions-runner-pricing), [Apple notarization](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution), [Apple Program $99](https://developer.apple.com/programs/).  
- Чужие бенчи (не наши): [FW#368](https://github.com/SYSTRAN/faster-whisper/discussions/368), [VI4IO 2026 PDF](https://hps.vi4io.org/_media/research/labs/2026/2026-02-deepak_budha-performance_benchmarking_and_evaluation_of_open_source_asr_frameworks_for_real_time_transcription-report.pdf).

---

## 12. Процесс (напоминание)

Issue закрывает исполнитель **сразу при мерже** PR со ссылкой на PR; `[DONE]` в заголовке вместо закрытия запрещено; probe-issues только по поручению владельца. Этот PR **не мержить** без явного запроса владельца/координатора (задание: только документ-оценка).
