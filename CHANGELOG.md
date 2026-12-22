# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

- **Короткое кросс-спикерное эхо 4–9 токенов (#268):** нечёткий фильтр #265 требовал ≥ 10 токенов и пропускал короткие почти дословные копии. Для полосы 4–9 токенов добавлено подавление при отношении длин ≥ 0.85 и Jaccard ≥ 0.90; окно ~2 с по `captured_at` сохранено, плюс перекрытие интервалов сегментов ≥ 0.5 с (полевые копии закрываются с разбросом в несколько секунд). Копии с лишним словом (Jaccard ~0.78–0.83), хоровые «да да» / «ну да» / «это да» и повтор через минуты не глушатся. RMS в гейт не введён: сигнал уже есть, first-wins без max-RMS. Issue остаётся открытым до merge.

## [0.1.38] — 2026-12-21

Полевые фиксы после 0.1.37: склейка reconnect, нечёткий фильтр эха и перезагрузка GigaAM при смене ASR-профиля. Подробности для пользователя: `docs/release-notes/v0.1.38-ru.md`.

- **GigaAM `set_profile` перезагружает веса при деградации (#59 / [#261](https://github.com/ca11mebaraka/jazz-scribe/pull/261)):** при лаге live переключает профиль `balanced`/`quality` → `fast` и реально грузит `v2_ctc` (обратно — `v2_rnnt`). Раньше для GigaAM менялось только имя профиля, модель оставалась прежней. `balanced`↔`quality` делят `v2_rnnt` и веса не перезагружают. Product default ASR не менялся. Issue [#59](https://github.com/ca11mebaraka/jazz-scribe/issues/59) закрыт.
- **Нечёткий фильтр кросс-спикерного эха (#264 / [#265](https://github.com/ca11mebaraka/jazz-scribe/pull/265)):** копия фразы с колонок часто отличается границами или ошибкой ASR. Точное равенство #258 (≥ 15 символов) сохранено. Нечёткое подавление только для содержательных реплик: с обеих сторон ≥ 10 токенов, отношение длин ≥ 0.85, Jaccard ≥ 0.80, окно ~2 с по `captured_at`. Короткие фразы нечётким фильтром не глушатся. Повтор через минуты не глушится. Сравнение идёт по canonical id после склейки roster (#263), first-wins без смены на max-RMS.
- **Склейка reconnect при join до left (#262 / [#263](https://github.com/ca11mebaraka/jazz-scribe/pull/263)):** если новый `participant_id` появляется за ≤60 с до `participant_left` старого с тем же нормализованным именем (ё→е, токены, кириллица↔латиница), roster сливает сессии в один canonical + `aliases`. Пока оба id живы, склейка по имени не делается (два разных человека могут совпасть по ФИО). Разные `identity`/`userId` блокируют склейку. Транскрипт после склейки пишет canonical id. После resume живые alias восстанавливаются из `events.jsonl`. Без identity остаётся риск ложной склейки двух гостей с одним именем в окне 60 с.
- **Локальный бот записи не в списке участников протокола (#262 / [#263](https://github.com/ca11mebaraka/jazz-scribe/pull/263)):** `scribeLocal` / `isLocal` не попадает в `participants.json` и в раздел «Участники».

## [0.1.37] - 2026-12-17

Полевые фиксы после live-приёмки [#254](https://github.com/ca11mebaraka/jazz-scribe/issues/254) (PR [#255](https://github.com/ca11mebaraka/jazz-scribe/pull/255), [#256](https://github.com/ca11mebaraka/jazz-scribe/pull/256), [#258](https://github.com/ca11mebaraka/jazz-scribe/pull/258)); research Stage 1 ASR. Подробности для пользователя: `docs/release-notes/v0.1.37-ru.md`.

- **Дедупликация эха между участниками (#254 / [#255](https://github.com/ca11mebaraka/jazz-scribe/pull/255) / [#258](https://github.com/ca11mebaraka/jazz-scribe/pull/258)):** одинаковые фразы (≥15 симв.) от разных `participant_id` в окне ~2 с — first-wins; окно считается по wall-clock `captured_at` (не по моменту ASR flush), чтобы deferred catch-up не глотал реальные реплики с разнесённым захватом.
- **`captured_at` для deferred-таймкодов (#254 / [#255](https://github.com/ca11mebaraka/jazz-scribe/pull/255)):** `AudioSegment.captured_at` + sidecar у `deferred_pcm/*.wav`; catch-up пишет `ts_start`/`ts_end` от захвата, не от `finish()`.
- **PCM silence watchdog (#254 / [#255](https://github.com/ca11mebaraka/jazz-scribe/pull/255) / [#258](https://github.com/ca11mebaraka/jazz-scribe/pull/258)):** при тишине PCM/`pcm_stats` и активных remote — phase `pcm_silence` + resume захвата; порог `JAZZ_PCM_SILENCE_SECONDS` (default 30); троттлинг повторных срабатываний watchdog.
- **Склейка участников в протоколе (#254 / [#256](https://github.com/ca11mebaraka/jazz-scribe/pull/256)):** canonical merge roster по `identity`/`userId` или нормализации имени (ё→е, токены) в окне leave→join 30 мин; `aliases` в `participants.json`.
- **Защита заголовка и пустых задач протокола (#254 / [#256](https://github.com/ca11mebaraka/jazz-scribe/pull/256)):** topic без маркера/decision/action → нейтральный `Встреча YYYY-MM-DD`; пустые `what` / discussion points / `- ` не рендерятся.
- **Троттлинг логов poll `hasStream:false` (#254 / [#256](https://github.com/ca11mebaraka/jazz-scribe/pull/256)):** пустые опросы логируются только на первом fail / transition, не каждые ~2 с.
- **Research: ASR Stage 1 spike (#251 / [#253](https://github.com/ca11mebaraka/jazz-scribe/pull/253)):** официальный GigaAM v4 `to_onnx` FP32; official INT8 recipe SKIPPED; experimental ORT INT8; bench + Windows launcher; Silero crosstalk на синтетике. Product default ASR без изменений. Docs outcomes ([#252](https://github.com/ca11mebaraka/jazz-scribe/pull/252)).

## [0.1.36] - 2026-12-13

Audit remediations and research docs on `main` after 0.1.35; docs/README sync; epics [#61](https://github.com/ca11mebaraka/jazz-scribe/issues/61) / [#114](https://github.com/ca11mebaraka/jazz-scribe/issues/114) closed (owner). Подробности для пользователя: `docs/release-notes/v0.1.36-ru.md`.

- **LLM `openai_compatible` (#235 / [#245](https://github.com/ca11mebaraka/jazz-scribe/pull/245)):** явный `provider=openai_compatible` больше не уходит в `OllamaProvider` по эвристике `/v1`; bare base URL нормализуется до `{root}/v1/chat/completions`. `hybrid` / `hybrid_v2` без изменений. Issue #235 **closed** (Dot VERIFIED).
- **Evals dashboard ложные регрессии (#236 / [#246](https://github.com/ca11mebaraka/jazz-scribe/pull/246)):** `compute_regressions` сравнивает только при совпадении `asr_profile` и множества `corpora[].id`; без профиля/корпусов на любой стороне — нет ложного алерта. Issue #236 **closed** (Dot VERIFIED).
- **Portable runbook links (#239 / [#244](https://github.com/ca11mebaraka/jazz-scribe/pull/244)):** относительные ссылки из `docs/runbook/**` на repo-only цели → GitHub `blob`/`tree` с пином `v{package_version}`; HARD gate zip не расширяли. Issue #239 closed with #244.
- **Research: GigaAM v2/v3/v4 spike ([#247](https://github.com/ca11mebaraka/jazz-scribe/pull/247)):** отчёт и bench на синтетических selftest-фикстурах.
- **Research: ASR migration assessment ([#248](https://github.com/ca11mebaraka/jazz-scribe/pull/248)):** оценка миграции на GigaAM v4 INT8 + ORT + Silero VAD (docs only; product default ASR без изменений).
- **Docs/README sync ([#243](https://github.com/ca11mebaraka/jazz-scribe/pull/243) + docs PR):** badge Release; продуктовый README; runbook/backlog/verification/Jev/AGENTS docs-gate; пакет **v0.1.36**.
- **Закрытие эпиков (owner):** [#61](https://github.com/ca11mebaraka/jazz-scribe/issues/61) чат встречи / команды протоколисту; [#114](https://github.com/ca11mebaraka/jazz-scribe/issues/114) JEV в тестировании (design).

## [0.1.35] - 2026-12-12

Packaging + updater hardening after 0.1.34 acceptance gaps (glossaries / docs paths) and overlay orphans.

- **Глоссарии в full zip (#237):** `config/asr_glossary.toml` + `config/glossaries/**` входят в portable; `verify_release_zip` / checklist `glossary-in-zip`. Пользовательский `config\asr_glossary.toml` **сохраняется** при full-обновлении; builtin packs в `config\glossaries\` обновляются из zip.
- **P0/P1 portable docs paths + gate (#240):** в zip — `docs/cli-options-ru.md` / `-en.md`, `examples/mock-first-meeting/`, `config/jazz-scribe.toml.example`, `config/selftest.toml`. Манифест `packaging/required-portable-paths.toml` (все HARD); checklist `portable-docs-paths`. `evals/**` и `config/evals.toml` — **repo-only**.
- **Updater orphan cleanup (#234):** full-канал `Invoke-SafeUpdate` удаляет orphan-файлы под managed-корнями (backup `will_delete` / rollback); fail-closed на ReparsePoint/junction.
- **Тише шум ASR (#234):** фильтр ожидаемого vendor-шума (`weights_only` FutureWarning, fp16 CPU log).
- **Acceptance checklist (#238):** zip↔portable-docs пункт в регламенте QA и шаблоне отчёта.
- **Known issue:** битые ссылки ранбука (~37) — [#239](https://github.com/ca11mebaraka/jazz-scribe/issues/239) (не раздуваем zip).

## [0.1.34] - 2026-12-12

Portable догоняет `main`: в zip 0.1.33 не было `llm`, `/scribe start|note|stop` и AudioWorklet-захвата (acceptance [#229](https://github.com/ca11mebaraka/jazz-scribe/issues/229), [#230](https://github.com/ca11mebaraka/jazz-scribe/issues/230)). Новых зависимостей нет; отпечаток рантайма не менялся.

- **`llm` (#215):** `llm ollama-install|ollama-serve|ollama-stop|ollama-status|pull` — portable Ollama без прав администратора (HTTPS + sha256 по `packaging/ollama.manifest.json`, распаковка в `runtime/ollama`, модели в `models/ollama`, только loopback). Бинарь Ollama **не** входит в zip; манифест попадает в zip. **Пин манифеста (`version`/`url`/`sha256`) остаётся незаполненным до решения владельца** — `ollama-install` без пина откажется качать.
- **`/scribe start | note | stop` (#223):** `start` — снять паузу/подтвердить запись, `note <текст>` — заметка в `manual_notes.jsonl` и раздел в `protocol.md` (без LLM-контекста, одна строка, блочная markdown-разметка экранируется), `stop` → `stop confirm` — выход с подтверждением (алиас `leave`). `pause|resume|status|leave` без изменений; kill-switch `JAZZ_CHAT_ENABLED`.
- **AudioWorklet-захват PCM (#220):** вместо устаревшего ScriptProcessor; формат `pcm_s16le@16000` прежний; `JAZZ_PCM_CAPTURER=auto|worklet|scriptprocessor` как аварийный переключатель.
- **Прочее с `main`:** harness замера ASR-латентности на Windows (#217), `run_meta` schema 2 + замер RSS по компонентам (#213), укрепление флагов bot/local участника SDK (#214), WARN лимита пути (~260) только на win32 (#212), обязательный Jev-гейт приёмки релизов (#210).
- **Windows: `llm ollama-stop|status` больше не шлёт Ctrl+C самому себе:** проверка живости PID использовала `os.kill(pid, 0)`, а на Windows `0` == `CTRL_C_EVENT` (KeyboardInterrupt в консоли/в CI py3.12). Теперь `OpenProcess` + `GetExitCodeProcess`.
- **Лаунчер:** `jazz-scribe.cmd --help` (статический баннер) теперь перечисляет `llm ollama-install|ollama-serve|ollama-stop|ollama-status|pull`.
- **Сборка:** `pip` в portable зафиксирован на `26.3` (как в zip 0.1.33). Плавающий pip (26.3 → 26.3.1) менял `pip-*.dist-info` и валил O4-гейт отпечатка относительно LogicBase.
- **Релизный контроль:** новый `scripts/verify_packaged_cli_surface.py` — в `release.yml` и CI-пакете упакованный CLI обязан показывать `llm` (5 подкоманд) и `/scribe start|note|stop` + `manual_notes`; zip, отставший от `main`, больше не пройдёт сборку.

## [0.1.33] - 2026-12-10

Самотест на своих MP3/WAV без корпуса: папка из `.env` или `--mp3-dir`, отчёт с текстом и RTF.

- **`JAZZ_SELFTEST_MP3_DIR` в `.env` + CLI `--mp3-dir`:** приоритет флаг > env > корпус. Относительный путь — от корня установки.
- **Плейлист из папки:** `.mp3` / `.wav` / `.m4a` / `.ogg` / `.flac` / `.opus`, natural sort (`2` перед `10`).
- **Длительность по заголовку файла** (WAV / MP3 Xing|CBR / FLAC), без новых зависимостей.
- **Декод non-WAV:** PyAV (пакет `av` уже был в portable) → ffmpeg в PATH → внятная русская ошибка. Новых зависимостей не добавлено.
- **Ошибка декода** попадает в строку отчёта и в `failed_checks`, а не молча в пустой текст / пустой протокол.
- **offline и live:** транскрипционный отчёт (текст, длительности, RTF); WER/CER только при sidecar `.txt`, иначе `null`.
- Живой прогон в комнате проверен: `room_created`, оба участника, непустой `full_asr_text` из захваченного звука.

## [0.1.32] - 2026-12-09

Logic-обновление снова распаковывает `.env.example`; fingerprint-скрипт в full-архиве; BOM для PS 5.1; полная заморозка portable-зависимостей.

- **Распаковка `.env.example` и других dot-файлов при logic-обновлении:** `Expand-SafeArchive` вызывал `Get-Item` без `-Force`. На Unix pwsh имена с ведущей «.» считаются скрытыми → «Could not find item» и exit 4 до замены updater. Добавлен `-Force`.
- **`runtime_fingerprint.ps1` в поставляемом full-архиве:** twin-скрипт кладётся в `scripts/` рядом с updater, предупреждение «logic fingerprint gate ограничен» уходит.
- **UTF-8 BOM для `.ps1` с non-ASCII** (иначе Windows PowerShell 5.1 читает как CP1251 и падает с ParserError) и **ASCII-only для `.cmd`** (cmd.exe / OEM без BOM).
- **Полная заморозка portable-зависимостей:** эталон `requirements/portable-freeze-0.1.31.txt` + расширенный `portable-constraints.txt` (транзитивные пакеты; явные torch/torchaudio/numpy — отдельно), покрытие freeze↔constraints в тестах на PR.

## [0.1.31] - 2026-12-08

При запуске live запрашивается URL конференции; токен в адресе маскируется.

- **`live` / `selftest --mode live`** спрашивают адрес комнаты при старте. Ввод применяется только к текущему запуску; Enter → берётся `.env` с явным сообщением. `.env` не изменяется и не создаётся.
- **`--room-url URL`** — задать адрес сразу, без приглашения; перекрывает `JAZZ_ROOM_URL`. **`--no-ask-url`** — не спрашивать (скрипты, автоматизация).
- Приглашения нет при неинтерактивном stdin, с `--mock`, `--room-url`, `--no-ask-url`. Остальные команды stdin не читают.
- `psw=` маскируется как `***` в приглашении, подтверждении, `--help`, `--explain`; в артефакты встречи токен не попадает.
- Адрес выставляется в `JAZZ_ROOM_URL` процесса до preflight, проверки секретов, `allocate_session_id` и спавна bridge — один адрес на весь запуск, без рассогласования папки встречи и подключения.
- Новый модуль `room_url.py` (маскирование, разрешение, применение) + 18 тестов.
- Документация: `docs/cli-options.yaml` / `-ru.md` / `-en.md`, runbook оператора, `cli-reference`, `.env.example`.
- **Сборка:** `hf_xet` запинен на `1.8.0` через `requirements/portable-constraints.txt` (pip `-c`).
- **Constraints — только транзитивные пакеты.** `numpy` в файл не входит: он ставится явным шагом в `package-windows.ps1` (форсирует ABI 1.x для onnxruntime 1.17.3), и именно этот шаг создаёт его маркер `dist-info/requested` в поставляемой сборке. Добавление numpy в constraints убирало маркер, и отпечаток расходился в обратную сторону (`only_in_base: numpy-1.26.4.dist-info/requested`). Незапиненная зависимость тянулась через `huggingface_hub` без верхней границы; `hf_xet 1.8.2` вышел 2026-12-08 18:25 MSK и изменил `hf_xet.pyd` с 9512960 на 10208256 байт, из-за чего гейт O4 отверг logic-пакет как «runtime lineage changed» при неизменном коде. Явный `pip install hf_xet==X` не годится: pip пишет `dist-info/requested` и удлиняет `dist-info/RECORD`, а это тоже файлы рантайма, и гейт снова видит дрейф (`record 701 -> 788`). Через constraints пакет остаётся транзитивным, как в 0.1.29/0.1.30. Теперь сборка воспроизводима.


## [0.1.30] - 2026-12-08

Справка по всем опциям на двух языках, ключ `--explain`, цепочка обновлений, Windows PowerShell 5.1 в CI.

- **CLI:** полное описание всех 173 опций и 29 команд на русском и английском. Источник истины — `docs/cli-options.yaml`; из него генерируются `docs/cli-options-ru.md` / `-en.md` и берутся тексты справки с пояснениями, поэтому они не расходятся.
- **`--explain`:** объясняет действия и опции словами, а не копией `help`. Три уровня: инструмент, команда, опция. Для сетевых и приватность-влияющих опций прямо указывает, уходит ли аудио/текст наружу.
- **`--lang ru|en|auto`:** язык справки и пояснений, default `ru`. Логи и сообщения об ошибках остаются русскими.
- Двусторонний тест дрейфа: опция в коде без описания и описание без опции в коде — обе ситуации валят тест.
- **Цепочка logic-обновлений:** при `installed < base_version` план по метаданным строится до загрузки, лимит 3 шага, откат к состоянию до цепочки. Флаги `-AllowChain` / `-Mode logic-chain`.
- **CI:** джоба Windows PowerShell 5.1 на `windows-latest` с проверкой мажорной версии; `package-windows` запускается на PR, включая негативную проверку гейта отпечатка.
- Убран пустой `needs: []` (вызывал startup_failure).
- README: размер logic-пакета приведён к факту (~0.4 MB).

## [0.1.29] - 2026-12-08

Logic-канал теперь работает не только на публикации, но и при применении.

- `runtime_fingerprint.ps1` сортировал пути через `Sort-Object` — культурно, а не по ординалам. `node_modules` вставал перед `node.exe`, и отпечаток PowerShell расходился с Python/zip, хотя дерево одно и то же.
- Следствие: `update-jazz-scribe.ps1` отвергал любой корректный logic-пакет кодом 5. Канал был мёртв на реальной установке, при формально правильном релизе.
- Сортировка переведена на `CompareOrdinal`, добавлен Pester-регресс.
- Проверено на 3000 реальных путях из архива 0.1.27: Python `484280bb`, старый PS `b12dbcc9` (расходился), новый PS `484280bb` (совпал).
- `-LogicZip` для офлайн-применения из локального файла (без GitHub).

## [0.1.28] - 2026-12-08

Logic-пакет снова публикуется: гейт совместимости сравнивал разные источники.

- Гейт O4 читал `RUNTIME_FINGERPRINT` из каталога сборки (27048 файлов, включая артефакты вне zip) и сравнивал с отпечатком архива (26855). Расхождение было гарантировано при любой сборке.
- При расхождении пакет удалялся с `exit 0` — канал умирал молча, CI оставался зелёным.
- Обе стороны теперь считаются одной функцией по записям full-zip (`scripts/gate_logic_fingerprint.py`).
- Дрейф валит сборку (`exit 1`) с diff-диагностикой: `only_in_base`, `only_in_current`, `size_changed`, первые 20 строк.
- `package-windows.ps1` синхронизирует `RUNTIME_FINGERPRINT` и отпечаток в манифесте logic из собранного zip, а не из обхода каталога.
- Тесты: `test_gate_logic_fingerprint.py`, расширен `test_runtime_fingerprint.py`.

## [0.1.27] - 2026-12-08

Обновление больше не требует скачивать 380 MB: релиз содержит два артефакта.

- Полный пакет `jazz-scribe-<ver>-win-x64.zip` — для первой установки и смены рантаймов.
- Logic-пакет `jazz-scribe-<ver>-win-x64-logic.zip` (~2-3 MB) — только изменённый код.
- Отпечаток рантайма `path-size-v1` как контракт совместимости: logic применяется только при совпадении, иначе обновление идёт полным пакетом.
- Применение атомарное: sha256 по каждому файлу, временная папка, бэкап `.update-backup-*`, откат при сбое, маркер `.update-in-progress.json`, защита от path traversal.
- Код выхода 5 — отпечаток не совпал, нужен полный пакет.
- `update-jazz-scribe.ps1` с `-Mode auto|full|logic`; `package-windows.ps1` с `-PackageKind full|logic|both`.
- Release workflow собирает и проверяет оба канала, включая gate отпечатка против предыдущего релиза.
- Runbook `docs/runbook/release-channels-ru.md`, design note `docs/design/release-channels-ru.md`.
- Устранён нестабильный `test_ingest_disconnect` на Windows.

## [0.1.26] - 2026-12-07

Запись завершается сама, когда закрывается конференция.

Bridge не слушал ни одного события об окончании комнаты и завершался только по
таймеру `JAZZ_BRIDGE_DWELL_MS` (15 минут по умолчанию) — после встречи
jazz-scribe продолжал работать до Ctrl+C.

- Подписка на `leave` (reason `callEnd`), `destroy` и `disconnected` из
  `@salutejs/jazz-sdk-web@26.11.23`: при любом из них сессия завершается штатно.
- `leave` с reason `localEnd` намеренно не завершает сессию — это наш
  собственный выход, и финальный PCM ещё нужно слить.
- Новое событие `room_ended` в `events.jsonl` с причиной.
- Таймер `dwellMs` сохранён как страховка от вечного висения.

## [0.1.25] - 2026-12-07

`live` больше не падает в сетях с корпоративным TLS-инспектором (DLP/прокси).

Node.js доверяет только встроенному списку корневых сертификатов, поэтому
загрузка Chromium обрывалась с `SELF_SIGNED_CERT_IN_CHAIN`, хотя Chromium и
Python используют хранилище сертификатов Windows и работают нормально.

- Node обновлён 22.12.0 -> 22.23.5 LTS: `NODE_USE_SYSTEM_CA` появился только в
  22.19.0, в прежней сборке переменная игнорировалась.
- Добавлен `live --trust-system-ca`: Node доверяет хранилищу Windows и при
  загрузке Chromium, и в bridge. Выключен по умолчанию — хранилище ОС шире
  встроенного списка Node, расширять доверие без запроса не нужно.
- Сообщение `chromium_blocked` подсказывает `--trust-system-ca` и ручную
  команду с `NODE_USE_SYSTEM_CA=1`, если в логе `SELF_SIGNED_CERT_IN_CHAIN`.

## [0.1.24] - 2026-12-07

Исправлена переносимость Windows-сборки: 0.1.23 на машине без Visual C++
падала в `--self-check` с `Could not find module ...libtorchaudio.pyd`. Причина —
архив не вёз CRT-библиотеки, которые на образе `windows-latest` есть в System32.

### Fixed

- Portable zip: `package-windows.ps1` копирует `VCOMP140.DLL`, `MSVCP140.dll`,
  `VCRUNTIME140.dll`, `VCRUNTIME140_1.dll` из `System32` в `runtime/python` и
  падает, если какой-то из них нет на образе сборки. Каталог приложения
  предшествует System32 в порядке поиска DLL, поэтому архив работает на чистой
  Windows без прав администратора и без установки распространителя.
- `libtorchaudio.pyd` импортирует `VCOMP140.DLL` (OpenMP), а `torch_cpu.dll` и
  `c10.dll` — нет. Поэтому `import torch` проходил, а падало только на
  torchaudio, который подтягивает `gigaam/preprocess.py`.
- Нативные ошибки загрузки: `gigaam_status()`/`faster_whisper_status()`
  (`asr_deps.py`), `live.py`, `selftest/live.py` ловят `(ImportError, OSError)`
  вместо только `ImportError`. `OSError`/`WinError 126` от отсутствующей DLL
  больше не выходит как `ОШИБКА [cli_unexpected]`, а превращается в сообщение с
  названием отсутствующей библиотеки и ссылкой на x64-распространитель.
- Новый `describe_import_failure()` и `missing_crt_dlls()` в `asr_deps.py`:
  определяют, каких CRT-библиотек нет ни рядом с `python.exe`, ни в `System32`,
  и подставляют это в текст ошибки.
- `self_check.py` и `doctor.py` сообщают «не работает» с причиной вместо
  «отсутствует» с текстом исключения.
- `verify_release_zip.py`: четыре CRT-DLL добавлены в `REQUIRED_SUFFIXES`, так
  что архив без них не проходит структурную проверку. Покрыто двумя тестами в
  `tests/test_verify_release_zip.py`.

## [0.1.23] - 2026-12-07

Кандидат Windows dry-run от `main` `a064b2a`. Тег `v0.1.23` и GitHub Release этим изменением не создаются. PR 118 не использовался.

Заметки оператора: [`docs/release-notes/v0.1.23-ru.md`](docs/release-notes/v0.1.23-ru.md).

### Fixed

- Quiet-clip preamp: RMS threshold 0.01→0.02 for distant/far-mic mid-quiet; keep short fillers `хм`/`эм`/`ээ` through no_speech filters. Distant gain=0.15 n=20 mean WER −0.36 pp; clean sealed ΔWER=0 on newly boosted clips.
- ASR polish: drop bare `джира`/`онколл` from DEFAULT glossary (everyday FP); keep letter-spell / nonsense phonetics. Neutral-ru + trap FP test; packs remain opt-in.
- VAD segmenter: `flush()` force-emits short backchannels below `min_utterance_s` (meeting end / leave no longer drops «Ок»/«Угу» without silence padding).
- ASR polish: high-precision IT phonetic / letter-spell dumps in DEFAULT glossary (`кубернетес`, `эс эл эй`, `эй пи ай`, `си ай си ди`, `кликхаус`, `прометеус`, `фаст апи`, …). Jargon asr-like term-acc ~9%→~29%; SOVA sealed ΔWER=0; expanded packs remain opt-in (no `спринт`/`бэклог` flip).
- VAD segmenter: regression tests for device sample-rate flush (#144) and short pauses (<silence_ms) staying in one segment.
- Selftest `meeting_ru`: +7 utterances (ITN dates/numbers, names, anglicisms, interruptions, short backchannels; second speaker).
- Selftest scorer: positional 1:1 alignment when ref/hyp counts match so high-WER SOVA paraphrases are not dropped as false `empty_hyp` (2→0 on n=160; sealed WER unchanged).
- Deferred/record ASR: release in-memory PCM after writing `deferred_pcm/*.wav` so long overload sessions do not double RSS; catch-up reloads from disk (RAM fallback if WAV write fails).
- Silence hallucination filters: drop near-exact «like and subscribe» / bare «Music» dumps; keep real speech mentioning music. SOVA sealed unchanged (postprocess-only).
- GigaAM longform stitch: overlap dedupe ignores edge punctuation (`.`, `,`, `!`), so chunk joins no longer double the overlapped words. Synthetic punct-broken overlap WER 0.57→0.00; SOVA sealed N/A (per-clip).
- ASR polish: high-precision GigaAM phonetic variants for product terms (`салютжас`, `джаз скрип`, `джигаэм`, `фасты уиспер`, `даблюарт`, `сипию`, `уиспер`). Golden `meeting_ru` WER 0.204→0.037; SOVA sealed unchanged. Everyday collocations like «профиль баланса» not rewritten; expanded jargon packs remain opt-in.
- Portable packaging review: `jazz-scribe.ps1` sets `PYTHONUTF8` like `.cmd`; self-check ABI gate for `numpy<2` / onnxruntime / ctranslate2 / torch; zip+Release verify spike ESM and ASR markers; long-path WARN in self-check.
- GigaAM portable Windows: read chunk WAVs with stdlib `wave` (optional `soundfile` if already installed) instead of gigaam 0.1.0's `ffmpeg` subprocess. Live ASR no longer fails with `WinError 2` when ffmpeg/sox are absent from the zip. `numpy>=1.26,<2` pin unchanged.
- Portable: pin `numpy>=1.26,<2` after gigaam (onnxruntime 1.17.3 ABI; Release 47636792056).
- Portable Release trim no longer deletes `numpy`/`torch` `testing/` modules (broke `import gigaam` after install in dry-run).
- Portable trim: only strip `*/tests` outside ASR packages; pre/post-trim import gate for whisper/gigaam stack; Release rehearsal branch `cursor/release-rehearsal-ff11` (no publish).

### Ночь 7 декабря, PR 119–188

Срез `main` до bump: pytest 1215 passed, 2 skipped (нет пакета `gigaam`), ruff 0.

- Каталог use-case и сквозные проверки утра (#119, #127, #131, #141, #146, #156, #162).
- Обрыв записи: битый jsonl и markdown долечиваются (#122, #134), wav продолжается без стирания (#133), ротация лога не затирает файл (#135), roster читается с диска (#136), fsync до replace (#154), отложенный PCM лежит на диске (#143).
- ASR: короткий «Ок»/«Угу» не теряется (#161, #183), смена частоты не смешивает буфер и не стирает старый wav (#144, #182), пауза закрывает реплику (#180), тихий вход усиливается (#169), таймаут не блокирует вызывающего (#125, #152), soft-cap не принимает новый звук поверх занятого воркера (#153), Ctrl+C на serve-ingest пишет протокол (#150).
- Глоссарий: IT-фонетика в default (#157), голые «джира»/«онколл» убраны (#167), битый и пустой файл не роняет полировку (#168).
- Live: новая папка не называется продолжением (#158), `kicked` ставит `left_at` (#168), нет места на диске — воркер жив (#181), закрытие окна консоли сбрасывает открытую реплику без ожидания ASR (#185), Ctrl+Break (#164).
- Windows: повтор `os.replace` и допись `transcript.md` / `chat.md` при WinError 32 (#163, #186, #187), межпроцессный lock папки (#165), консоль cp866/cp1251 (#166), длинный путь открывается расширенным префиксом Windows, короткий путь без него (#188).
- Имена: bidi и враждебный чат (#176, #177), пробел после запрещённого символа (#179), пустые имена и длинные строки протокола (#178), срез пути идемпотентен (#171), откат часов не дописывает новую встречу в старую папку (#184).
- Оператор: занятый порт и отсутствующий релиз названы по-русски (#175). Как резать 0.1.23 от текущего `main`: #174.

### Planned

- Authenticode / `signtool` for Windows portable (customer cert).
- Optional torch &gt;2.5.1 portable bump (see deps audit).

## [0.1.22] - 2026-12-06

Сводка ночных коммитов после v0.1.21 (кандидат для Windows-проверки; GitHub Release publish — после dry-run):

### Важно: live 48 кГц без ресемпла (WER cliff)

**Симптомы на реальных встречах (до фикса):** Chromium/WebRTC часто отдаёт PCM на **48 кГц**, хотя `AudioContext` запрашивает 16 кГц. Без ресемпла ASR (GigaAM/Whisper) трактовал буфер как 16 кГц → речь звучала **ускоренной ~3×**, обвал WER, пустые/галлюцинированные сегменты при «нормальном» offline на тех же WAV 16 кГц.

**Где проявлялось:** SaluteJazz SDK capture (`join_host` / Opus→WebRTC), selftest audio-spike tone/playlist на 48 кГц, симулятор `unusual_rate_frames`. Mock bridge по умолчанию 16 кГц — путь чистый.

**Исправление (waves 7–8):** bridge `resampleFloat32` до IPC (тег `sample_rate=16000`); Python `prepare_pcm_for_asr` / `GatedAsrEngine` — mono + anti-alias resample + soft-normalize; live-лог `sample_rate_mismatch` при кадре ≠16 кГц; регрессии 8/16/24/44.1/48 кГц и stereo→mono.

### ASR / глоссарии

- GigaAM: configurable chunk length/overlap/pause-snap, longform stitch (default 20 s / 0.5 s overlap / ±1 s pause-snap, hard-clamp ≤25 s), `_CHUNK_SAMPLES` test contract; Whisper beam/temp knobs; language router + contention-sim; RSS plateau (VmRSS / Windows `GetProcessMemoryInfo`) + cache release; RU polish (particle hyphens, number phrases longest-first); layered `glossary.toml` resolve + participants glossary + `glossary suggest` / `explain`; opt-in jargon packs + FP/ROC; SOVA RuDevices n=160 hillclimb tooling.
- Soft-load corrupt glossary/evals; MockAsrEngine `set_profile` aligned with `PROFILE_MODELS`; ASR timeout watchdog + deferred live ASR / catch-up; word attribution accuracy; long-sim regression gates + SOVA WER ceiling (wave 6).
- Audio-path quality (wave 7): anti-alias 48k→16k resample before ASR; soft-limit / peak-normalize; VAD RMS 0.008; packet-loss→WER curve on SOVA-like subset; `--asr none` record-only + streaming WAV + header recover after SIGKILL; shared ASR pool for concurrent meetings.
- Wave 8: path audit + boundary regressions; live vs offline WER gate; deferred/load still forces 16 кГц on catch-up.
- Wave 9: overload→deferred under async backlog; 4 concurrent ASR workers with per-meeting protocol/recording; night docs/runbook sync.
- Wave 10: `jazz-scribe preflight` (disk→WAV hours, RAM, models, SaluteJazz DNS/TLS without secrets, env presence, Windows sleep, ASR RTF self-probe); live runs lightweight preflight (warnings only).
- Wave 11: live `run_meta` aggregates `p50_latency_ms`/`max_latency_ms`/`peak_rss_mb` (#52); Windows ASR latency procedure doc (#55 partial); `--asr none` UX line; bridge `display_name_rename` coverage >98%.
- Wave 12: `jazz-scribe chaos-soak --seed/--hours` (mock chaos matrix + invariants); overflow always logged to `events.jsonl`; nightly short seeds `1,8,21`.
- SOVA channel robustness (noise/reverb/telephony) + soft degrade levers; **long-gap** concat diagnosis (**+3.7 п.п.** WER vs joined clips на default chunk 20/ov 0); nightly SOVA WER watch pin.
- Glossary ASR-like term bench: packs vs default **+91 п.п.** term-acc, SOVA WER flat → packs остаются **opt-in** (не product default).

### Live / bridge

- Mid-session reconnect + track-ended re-attach; bridge crash resume; `/scribe` rate-limit + chat sanitize; live alerts (`JAZZ_ALERT_*`); SIGTERM/Ctrl+C → protocol; `resilience-load`; transcript dedupe; RU operator errors with hints; mock-SFU leave/join races; Node c8/lint/process guards (wave 5); live `--glossary-file`/`--participants` + dynamic roster polish; deferred stitch E2E (wave 6).
- Wave 7: browser resample to 16 kHz; soft overdrive clip; process_guards scrub secrets in logs/argv; artifact secret scanner; meetings root `0700`; concurrent meeting helpers.
- Wave 11: Node display-name rename edge tests; record-only console hint.
- Wave 12+: chaos scenarios auth-refresh / 3h soak / dual-session / host-close (mock helpers).

### Протокол

- Golden suite rounds 2–8: hard/held-out/probe/adversarial, Moscow deadlines, taxonomy, ASR WER curve, format/determinism, Jev latency p95, deadline/owner/cancel floors, md/json/html export; extractive levers; ZoneInfo→UTC+3 fallback without tzdata; role remap (dev/validation/test/probe); sealed probe-v2/v3/v4; oral normalize + optional pymorphy3 + confidence threshold; Ollama `/api/chat` + OpenAI-compat providers with retries; hybrid rules→LLM verify; `eval_protocol_llm.py`; published vs honest metrics (`dev_hard_ci` floors).
- Round 9–10: local LLM/hybrid eval; **ADR 0012** (default `none` без endpoint, `hybrid` при локальном LLM); **`hybrid_v2`** — rules для decisions + LLM для actions; CPU latency knobs (`max_tokens`/chunk). Честный выигрыш на probe ожидает **≥3B** (1.5B ≈ rules на decisions).

### CLI

- `jazz-scribe doctor` (`--json` / `--no-network` / `--min-free-mb`); `preflight` (`--url` / `--hours` / `--no-asr-probe`); `chaos-soak` (`--seed` / `--matrix` / `--ci-short`); `glossary suggest|explain`; `completion`; did-you-mean; RU exit codes/`--debug`; `protocol` accepts meeting folder path; `simulate --protocol none|skip` clarified; Windows cp1252-safe `--help`; meetings id sanitization; UTF-8 dotenv BOM strip.
- Settings SSoT (`jazz_scribe.settings`: CLI > env > toml > default) + logging setup (redaction/rotation).

### CI / релиз

- Coverage floors + py3.11/3.12/3.13 matrix; pwsh Pester; main push concurrency no longer cancels sibling runs (`158bee2`); release dry-run/zip gates/repro manifests; pre-release checklist; dual_join env leak fix; clean-install + README snippet gates; Windows tzdata/coverage floor fixes.
- Package push smoke: `-SkipGigaAM` + `JAZZ_SKIP_PREFLIGHT`; release zip по-прежнему полный Whisper+GigaAM/CPU torch **2.5.1** (bump torch — отдельный тикет; Authenticode — нет, только SHA256).
- Docs drift autocheck (`tests/test_docs_cli_drift.py`); deps audit + SBOM refresh.

### QA

- Night core/CLI rounds 2–10: mutmut vad+memory ≥70%, flake hunt, e2e mock, perf/privacy, Windows durability/fuzz/compat; candidate gate; morning checklist; `examples/mock-first-meeting/`; docs/runbook sync. Reports under [`docs/verification/`](docs/verification/).

### Added (detail)

- Live resilience / night QA (waves 1–12): RU errors, ASR recovery/overflow, disk/log rotation, sims, language router, RSS plateau, reconnect, `/scribe` limits, alerts, SIGTERM→protocol, selftest corpora incl. **`five_speakers_ru`**, Windows `--self-check` / `doctor` / `preflight` / `chaos-soak`, mock-SFU races, deferred ASR, long-sim gates, glossary/participants live polish, selftest live engine/model/version, audio-path WER curve, bridge secret scrub, concurrent meetings, record-only WAV recover. Report: [`docs/verification/qa-night-live-2026-12-06-ru.md`](docs/verification/qa-night-live-2026-12-06-ru.md).
- Protocol golden suite + rounds 2–10 + Jev fixtures; local judge `jazz_scribe.llm.golden_score`; hybrid_v2; [`docs/verification/qa-night-protocol-2026-12-06-ru.md`](docs/verification/qa-night-protocol-2026-12-06-ru.md).
- Opt-in RU jargon packs under [`config/glossaries/`](config/glossaries/); `glossary suggest` / `explain`; [`docs/design/jargon-sets-ru.md`](docs/design/jargon-sets-ru.md).
- Windows updater `scripts/update-jazz-scribe.cmd` / `.ps1`; docs hub; ADRs 0007–**0012**.
- Example project [`examples/mock-first-meeting/`](examples/mock-first-meeting/) (mock → protocol + test).

### Changed (detail)

- Extractive protocol builder levers; architecture/runbook/cli-reference sync with night tip; bridge RU reconnect hints; `load-sim --async-asr` / `--measure-ram`.

## [0.1.21] - 2026-12-05

### Changed

- Portable Windows zip installs **`[asr-gigaam]`** (CPU torch + gigaam) alongside Whisper so RU `asr=auto` actually selects GigaAM.
- Live **selftest** keeps `asr=auto` (no longer remaps `auto`/`mock` → `faster_whisper`); report records resolved engine/model (e.g. `gigaam/v2_rnnt`) and prints a clear fallback note if GigaAM is missing.
- Whisper fallback profile **`balanced` → `medium`** (SOVA: better WER than `large-v3-turbo`, less RAM); `quality` still maps to `large-v3-turbo`.
- `--self-check` reports `asr-gigaam`; release workflow verifies GigaAM import and `live --asr auto` dependency line.
- Docs/README/packaging: first-run GigaAM download ≈449 MiB, fallback messaging.

## [0.1.20] - 2026-12-05

### Added

- External eval corpus SOVA RuDevices (tier 5, real RU speech): `evals fetch-corpus sova`, manifest-only in git, audio in app-home cache; baseline + optional nightly step (HF network, non-blocking).
- GigaAM portable long-audio path: fixed ≤20 s chunks when utterance >25 s (no pyannote).

### Changed

- GigaAM profile model ids: `fast→v2_ctc`, `balanced/quality→v2_rnnt` (legacy `e2e_*` invalid in `gigaam` package).
- Default `live` ASR engine: **`auto`** — language `ru` prefers GigaAM when `[asr-gigaam]` is installed, else Whisper; non-RU prefers Whisper first.
- Offline selftest honors `--no-asr-polish`.
- Roadmap + SOVA baselines updated with real-speech measurements ([`sova-gigaam-candidates-2026-12-05`](docs/verification/sova-gigaam-candidates-2026-12-05/)).

### Fixed

- Live dual-join: pass absolute `SELFTEST_RESULT_JSON` and `mkdir` parent before write (Windows ENOENT under `bridge/meetings/…` when Node cwd is `bridge/`).
- Live utterance carve: search window lengths near ref size instead of always `n+2` (stopped empty s3 / false `attr=False` when concat WER was 0).

## [0.1.19] - 2026-12-05

### Added

- Post-ASR polish (default ON): RU number/date canonicalize + configurable IT/Jazz term glossary; `transcript.jsonl` keeps `raw_text` when it differs from polished `text`.
- CLI: `--no-asr-polish`, `--asr-glossary-file`; sample `config/asr_glossary.toml`.
- Scorer number/synonym canonicalize for fair WER; baseline `evals/baselines/balanced-t0-t2-0.1.19.json`; report [`docs/verification/asr-polish-0.1.19-ru.md`](docs/verification/asr-polish-0.1.19-ru.md).

## [0.1.18] - 2026-12-05

### Added

- Packaged espeak-ng WAV fixtures for `hard_terms_ru` (T2) and `fast_speech_ru` (T3); offline fixture selftest no longer falls back to silence on those corpora.
- Recalculated offline baseline T0–T2 (`docs/verification/evals-baseline-0.1.17-ru.md` / `evals/baselines/`).

## [0.1.17] - 2026-12-05

### Added

- Автономный цикл evals (эпик #108, PR A–E): дизайн, фикстуры tiers T0–T4, `evals loop` / `status` / `hillclimb`, history/report, анализ baseline + promote/rollback, one-lever hillclimb (offline).
- Опциональный Jev protocol judge на синтетических golden (`evals loop --jev`, Selectel `/aig/v1/decisions`, секрет `TYPESAFE_API_KEY`); CI smoke без облака.
- `evals loop --no-perfect-hyp` для offline-прогона с реальным ASR (fixture WAV + faster-whisper).

### Fixed (накоплено с 0.1.13–0.1.16, в релизе для операторов)

- Portable Windows: WinError 2 на pruned `esbuild`/`npx` — prebuilt host bundle + portable Node (0.1.13).
- Rename display name через ditox/`updateParticipantName` + префиксы в чате (0.1.14).
- Dual-join timeout / Chromium / dwell / configurable wall timeout (0.1.15).
- UTF-8 pipe drain + early result file при hang на leave (0.1.16).

## [0.1.16] - 2026-12-05

### Fixed

- Live dual-join on Windows: read Node pipes as binary and decode with `errors=replace` so a cp1251/Chromium byte (e.g. `0x93`) cannot kill the stderr reader and stall the child after `same_room`.
- Emit dual-join/spike JSON (and `SELFTEST_RESULT_JSON`) **before** leave/close; Python recovers that file on wall-clock timeout instead of only writing an empty-stdout infra envelope (customer v0.1.15 hang).
- Bounded leave + force-close stages after early emit; dual-join wrapper kills the spike child after a post-result grace so teardown hang does not burn the full timeout.

## [0.1.15] - 2026-12-05

### Fixed

- Live dual-join: catch `TimeoutExpired`, kill the Node/Chromium process tree, write stdout/stderr artifacts and print a tail + hint (exit 2) instead of a traceback.
- Portable Chromium: always pass `PLAYWRIGHT_CHROMIUM` / `CHROME_PATH` as Playwright `executablePath` (env alone was ignored); fail fast when Chromium is missing; remove `npx` fallback from dual-join wrapper.
- Bounded `page.evaluate` / page-ready timeouts with forced Chromium close; stage logs (`browser_launch`, `create_room`, `join_speaker`/`join_scribe`, audio inject).
- Selftest clears inherited `JAZZ_BRIDGE_DWELL_MS` (live default 900000) so dual-join never sits in sdk_session 15m dwell.
- Dual-join: no unhandled speaker rejection during room poll; Chromium launch timeout closes late browser; Ctrl+C kills process tree; live loads `.env` before timeout resolution.

### Changed

- Dual-join wall timeout is configurable via `--timeout` / `JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S` (clamped 30–900s).

## [0.1.14] - 2026-12-05

### Fixed

- Mode markers in bot name: public `JazzRoom` has no `setUserName`/`updateParticipantName` — rename now goes through ditox room context + Next `$room.updateParticipantName`, join passes `withAnonymousJoin({ userName })`, and bot chat bodies get `🔴`/`⏸`/`⏹` prefixes as a fallback when the client freezes the sender label. Diagnostics: `display_name` request + `bridge_status` result in `events.jsonl` and console. Safe console print on Windows cp1252.

## [0.1.13] - 2026-12-05

### Fixed

- Portable Windows live selftest: do not invoke pruned `esbuild`/`npx.cmd` (WinError 2); ship/use prebuilt `selftest_audio_spike_host.esm.js`, resolve portable `runtime\node\node.exe`, and return exit 2 with a hint instead of a traceback. `--self-check` fails when the live host bundle/Node is missing.

## [0.1.12] - 2026-12-05

### Added

- Roster display name shows recording mode by default (`🔴` / `⏸` / `⏹`) via live SDK rename (`set_display_name`); disable with `JAZZ_SCRIBE_MODE_IN_NAME=0`.
- Live selftest corpus path: local/fixture TTS → path C playlist publish → remote PCM capture → Whisper ASR → WER/CER/attribution with stage timings and scaled timeout (`--corpus smoke_ru|meeting_ru|multi_speaker_ru`). Measured smoke_ru warm wall ≈76 s (see `docs/verification/selftest-live-smoke-2026-12-05/`).

## [0.1.11] - 2026-12-05

### Added

- Portable `/scribe` ACL via `.env`: `JAZZ_SCRIBE_OPERATORS=Николай` (and `OPERATOR_IDS` / `COMMAND_ALLOW`); `OPERATORS=*` / `COMMAND_ALLOW=any` for all participants (default off) with disclosure + console warning — leave still needs confirm.
- Denial reply hints how to enable operators when the whitelist is empty.

### Fixed

- Dedupe SDK `chat_message` echo in `events.jsonl` by `message_id` (bot self-replies).
- Do not ASR profile-downgrade after `left` / Ctrl+C while draining the queue.

## [0.1.10] - 2026-12-05

### Added

- Meeting chat + `/scribe` commands: IPC v1.1 duplex control, `chat.jsonl`/`chat.md`, ACL parser, pause/resume PCM gate, leave/status + chatPlugin live path, user-guide/privacy — #61/#63–#68 (PRs #83/#85/#91–#93/#95).
- Live selftest orchestrator (`jazz-scribe selftest --mode live`): dual-join path C → RMS/latency/loss report json/md — #76/#77.
- Multi-speaker attribution scoring on `multi_speaker_ru` corpus — #78.
- Privacy/testing disclosure for selftest roles; optional `Selftest live` workflow (skip without secrets) — #79/#80.
- Selftest dual-join harness: createRoom + two contexts + disclosure names (`jazz-scribe selftest-dual-join`) — #73.
- Spike #72: selftest speaker audio publish via WebAudio `MediaStreamDestination` → `setUserAudioInput` (go); probe scripts + [`docs/design/selftest-spike-result-ru.md`](docs/design/selftest-spike-result-ru.md).
- Selftest corpus fixtures (`smoke_ru` / `meeting_ru` / `multi_speaker_ru`) and local-first TTS providers (`silence` / `fixture` / `espeak-ng` / `piper`; cloud opt-in only) — #74.
- Offline selftest scorer: RU normalize, WER/CER, utterance align, speaker attribution, json/md reports, profile thresholds, baseline compare; CLI `jazz-scribe selftest --mode offline` — #75.

### Fixed

- Selftest live workflow: install Chromium via locked `playwright-core`; do not remap infra exit 2 to success when `JAZZ_SDK_KEY` is set (#97).

## [0.1.9] - 2026-12-05

### Fixed

- Live ASR: VAD utterance chunks (≈0.8–20 s) instead of fixed 2 s windows; async backlog queue so PCM is not silently lost while Whisper is busy.
- `WhisperModel(cpu_threads=physical_cores)`; lag downgrade `balanced→fast` now reloads **small** (not a label-only change on turbo).
- Bridge: `track_subscribed` logging + late-joiner attach/poll so second speakers (e.g. Anton) get an audio track when published.
- Thread-safe `MeetingStore` JSONL writers; ASR profile reload only on the worker thread; release previous Whisper weights before loading the next profile.
- Bridge attach: reserve capturer before await (no double AudioContext); purge local/bot from pending poll; `trackAdded` requires audio evidence.
- `finish()` stops new PCM before the ASR sentinel (late frames → `lost_audio_seconds`); async idle gaps no longer inflate `max_queue_lag`.
- Windows `physical_cpu_count` uses Win32 `NumberOfCores` (no SMT half-heuristic).

### Added

- `run_meta.json`: `median_rtf`, `max_queue_lag_seconds`, `lost_audio_seconds`, `cpu_threads` (#52).

## [0.1.8] - 2026-12-05

### Fixed

- Whisper silence hallucinations: expanded RU block-list/regex (субтитры, корректор, DimaTorzok, «Продолжение следует», …); low-energy / no_speech / avg_logprob gates; keep short real speech (e.g. «Угу»).
- Live sessions no longer share `meetings/live`: each run gets `meetings/<YYYY-MM-DD_HH-MM-SS>_<room>/` plus `meetings/LATEST`; `meetings list` / `purge` updated.
- Extractive protocol samples discussion/summary across the whole transcript (no hard drop of the tail after 8 lines); topic from content, not the first line.

## [0.1.7] - 2026-12-05

### Fixed

- Ingest TCP: peer disconnect on Ctrl+C / bridge stop (`ConnectionResetError` / `BrokenPipeError` / `ConnectionAbortedError`, WinError 10054) is treated as normal shutdown (debug log only, no console traceback).

## [0.1.6] - 2026-12-05

### Fixed

- Whisper weights: download via `huggingface_hub.snapshot_download` into flat `models/faster-whisper/<name>/` (no Windows HF symlink cache); integrity check (`model.bin`, `config.json`, `tokenizer.json`, `vocabulary.*`) with auto re-download after interrupted/partial fetch.
- Accept `HF_API_KEY` as alias for `HF_TOKEN` from `.env`.

## [0.1.5] - 2026-12-05

### Fixed

- Windows `cmd.exe` cp1252: `--fetch-models` / `live` no longer crash on Unicode messages (`≈`, `—`, `…`); launcher sets `PYTHONUTF8=1`.

## [0.1.4] - 2026-12-05

### Fixed

- Portable zip now installs `jazz-scribe[asr-whisper]` into embeddable Python (faster-whisper + deps) so `live --asr faster_whisper` works without manual pip.
- `self-check` reports `asr-whisper faster_whisper=…` and **fails** on portable layouts missing it; CI/release verify `import faster_whisper` via extracted zip + cmd.exe exit code.
- `live` / `--fetch-models` fail-fast (or auto-pip on portable) with a one-line Windows install hint; Whisper load prints HuggingFace download progress path under `models/faster-whisper`.

## [0.1.3] - 2026-12-05

### Added

- `jazz-scribe.cmd live` — одна команда для живой записи: читает `.env`, поднимает ingest + SaluteJazz bridge, Ctrl+C → `protocol.md`; лог bridge в `logs/`.
- Packaging builds `bridge/browser/join_host.bundle.js` before pruning devDependencies.

### Changed

- User guide: точные команды live из portable zip (вместо «см. runbook»).

## [0.1.2] - 2026-12-05

### Fixed

- `jazz-scribe.cmd`: strip trailing `\` from `JAZZ_SCRIBE_HOME` so quoted `--app-home` is not corrupted on Windows (`--self-check` / `--fetch-models`).
- CI/release portable verify: invoke launcher via `cmd /c` so a failed self-check fails the job.

## [0.1.1] - 2026-12-05

### Changed

- ASR profiles: `balanced` / `quality` → faster-whisper **`large-v3-turbo` int8**; `fast` остаётся на **`small`** (низкая RAM / запас по N speakers).
- Turbo short-chunk anti-hallucination: stricter VAD/`min_chunk_s`/`no_speech`/`compression` thresholds, repetition post-filter, expanded blocklist.
- ~5 GB RAM warning + auto-fallback to `medium`/`small` (free-RAM probe) or explicit `--asr-low-memory` / `--asr-model`.
- `packaging/models.manifest.json` v2: disk/RAM estimates for profiles; `--fetch-models` prints size hints (slim portable zip still excludes weights).
- Docs: ADR-0002, `docs/research/asr-cpu.md`, user-guide, README, ASR/portable runbooks updated for turbo primary + v0.1.1.

### Fixed

- Short turbo segments less likely to emit subtitle-like or repetitive junk after post-filter.

## [0.1.0] - 2026-12-05

### Added

- **M5 harden:** meeting retention `meetings list|purge`, bridge TCP reconnect with backoff + `bridge_reconnected`, load simulator `load-sim` with RTF proxy, ASR lag → `asr_profile_changed`, release workflow on `v*` tags, live-join verification runbook for #4 ([`docs/runbook/live-join-verification.md`](docs/runbook/live-join-verification.md)).
- **M0 foundation:** repository scaffold — `.gitignore`, MIT license, issue/PR templates, Windows CI smoke pipeline, `CONTRIBUTING.md`, docs tree (architecture C4 stubs, ADR index + template, runbook/config/privacy/testing, Markdown backlog), minimal `jazz-scribe` Python package and smoke test, `.env.example`.
- **M1 research (proposed ADRs):** SaluteJazz Web SDK join (`0001`), CPU ASR (`0002`), LLM provider layer (`0003`), portable Windows packaging (`0004`), Python+JS bridge (`0005`) + research notes under `docs/research/`.
- Secret helper `jazz_scribe.secrets` for `JAZZ_SDK_KEY` / `JAZZ_SDK_KEY_FILE` (no value logging).
- **M2 skeleton:** IPC framing v1, meeting store, roster with rejoin, fixed-window segmenter, mock ASR, room simulator, incremental `transcript.jsonl`/`transcript.md`, CLI `simulate`/`replay`, `docs/architecture/ipc.md`.
- **M3 protocol LLM:** `LLMProvider` factory (`none` / local `openai_compatible` / `gigachat` with `allow_cloud`), extractive fallback, hierarchical chunk→merge, Russian prompts, `protocol.json` + `protocol.md`, CLI `protocol` / `simulate --protocol`.
- **ASR + bridge:** engine factory (gigaam/faster_whisper/mock/auto), energy/Silero VAD, TCP ingest server, Node SaluteJazz bridge (`bridge/`) with mock + SDK session scaffold.
- **M4 portable Windows:** `jazz-scribe.cmd` / optional `.ps1`, `--self-check`, `--fetch-models` + `packaging/models.manifest.json`, ASR profile specs + lag downgrade helper, `scripts/package-windows.ps1`, CI `package-windows` artifact `jazz-scribe-*-win-x64.zip`, runbook [`docs/runbook/portable-windows.md`](docs/runbook/portable-windows.md).
- LLM protocol quality hardening for #23: stricter schema validation, `open_questions` object normalization, `meta.elapsed_ms` timing, and new golden/live protocol tests.
- Local LLM runbook (`docs/runbook/llm-local.md`) and verification report on real + synthetic RU transcripts (`docs/verification/llm-protocol-report-2026-12-05.md`).
- RU ASR CPU benchmark report for profile tuning: faster-whisper `small`/`medium`/`large-v3-turbo` + portable GigaAM (`onnx-asr`) with WER/RTF/RSS output in `docs/verification/ru-asr-cpu-benchmark-report-2026-12-05.md`.
- Synthetic RU benchmark script `scripts/benchmark_ru_asr.py` (no secrets, no model weights in git).
- Live SaluteJazz SDK join via Playwright + browser bundle; invite `?psw=` codec; `JAZZ_ROOM_URL` parsing; roster sync; PCM stats; live verification report for #4.
- Bridge launch helper + synthetic MediaStream PCM smoke tests.
- Live retest evidence `live-pcm-fix-1` for #16/#17 (two speakers, non-zero maxRms, separate tracks).

### Changed

- Version **0.1.0** — portable packaging + harden/retention/load-sim documented for release zip `jazz-scribe-0.1.0-win-x64.zip`.
- ADR-0003: **accepted** — local LLM default; cloud optional via `allow_cloud`; M3 implementation.
- ADR-0004, ADR-0005: **accepted** (portable Python/Node/Chromium in user profile OK).
- Tracker: GitHub Issues + `docs/backlog.md` only (no GitHub Projects / custom Labels).
- Privacy retention section: concrete CLI for purge/list.
- Russian LLM prompts updated for stronger anti-hallucination guidance and clearer chunk/merge constraints.
- Local model default updated to compact CPU profile (`qwen2.5:1.5b-instruct-q4_K_M`) for OpenAI-compatible providers.
- Whisper decode options: RU initial prompt + glossary, beam by profile, `no_speech_threshold`, `compression_ratio_threshold`, and output anti-hallucination post-filter.
- Portable faster-whisper download root under `JAZZ_SCRIBE_HOME` / user profile; `asr_chunk` latency/RTF/CPU events.
- Local scribe marked `bot: true` / `scribeLocal: true` in bridge events; SDK `sdkBot` documented as always null (#18).
- Release/version alignment for `v0.1.0`: docs, packaging text, README and smoke assertions now point to `0.1.0`.
- CI/release packaging now re-opens the produced zip and runs `jazz-scribe.cmd --self-check` from the extracted portable layout.

### Fixed

- Hardened local meeting artifacts with owner-only permissions on POSIX (`0700` for meeting dirs, `0600` for files) on write paths and self-check bootstrap.
- Live bridge no longer passes room passwords through `page.evaluate` args; browser join config now separates public values from secrets.
- Headless PCM silence: ignore Playwright `--mute-audio` so remote WebRTC tracks produce non-zero RMS (#16).
- Bridge Chromium PCM smoke skips when browsers are not installed (keeps CI `npm ci` without Playwright browsers from hanging).
- faster-whisper transcribe uses float32 PCM (avoids PyAV `metadata_errors` break on newer `av`).

### Docs

- README rewritten in Russian for the user release scenario.
- Added `docs/runbook/user-guide-ru.md` with Windows 10/11 no-admin setup, ASR profiles, LLM options, storage, ethics, and release limitations.

### Security

- Secrets patterns ignored by default (`*.env`, `secrets/`, model weights, meeting outputs, `jazz_sdk_key*`).
- SaluteJazz Studio key via **`JAZZ_SDK_KEY`** (or gitignored external file); never commit; rotate on leak (runbook).
