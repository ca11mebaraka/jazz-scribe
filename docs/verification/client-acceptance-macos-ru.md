# План клиентской приёмки — macOS (MacBook Air M3)

Документ для **владельца** и **локального ИИ-агента** на **MacBook Air M3, 24 ГБ**.  
Платформа артефакта: **darwin / arm64**. Оболочка: **zsh**.  
Без admin / Homebrew / `sudo`. Обновление продукта — только новым zip (не `pip install`).

Сверка команд: `src/jazz_scribe/cli.py` / `live.py` на `main`; лаунчер/zip — `jazz-scribe.sh`, `scripts/package-macos.sh`, `docs/runbook/macos-acceptance-ru.md` (**только** #208/`macos/mvp-combined`). Живой оператор SaluteJazz: `docs/live-operator-runbook-ru.md`.  
Параллельный Windows-план: `docs/verification/client-acceptance-windows-ru.md` (та же схема `acceptance-report.json`).

**Живые проверки — только SaluteJazz** (`@salutejs` / `bridge/`, `https://salutejazz.ru`). Любые другие конференц-платформы **не** являются целевыми и в этом плане **запрещены**.

**Честно:** этот план **написан в облачном агенте без живого Mac**. На M3 **ничего не прогонялось**. Цифры RTF/RAM/температуры заполняет только локальный агент/владелец.

---

## 0. База: что на `main`, что требует открытых PR

Сверка `gh` / `git fetch` на момент аудита (**2026-12-21**, Europe/Moscow):

| Ref | Commit | Версия (`pyproject.toml`) |
|-----|--------|---------------------------|
| `origin/main` | `046fa204e53e813efb4eccf47e3425b5c49ea71f` | **0.1.37** |

Влито (учтено в базе): #215–#224, #228, #232–#233, #245–#249, #252–#253, #255–#256, #258–#259, #261 (в т.ч. release **0.1.37**). Трекер живой приёмки M3: [#250](https://github.com/ca11mebaraka/jazz-scribe/issues/250). **Не** влито (открыто / в приёмке): #208, #209, #211 — macOS MVP **не** считать shipped.

### Уже в `main` (колонка «Требует PR» = `main` / «—»)

| PR | Что даёт для macOS-приёмки |
|----|----------------------------|
| [#212](https://github.com/ca11mebaraka/jazz-scribe/pull/212) merged | `self-check`: WARN лимита пути Windows (~260) **только** на `win32` — на darwin ложного WARN нет |
| [#215](https://github.com/ca11mebaraka/jazz-scribe/pull/215) merged | Portable Ollama CLI (`llm ollama-*`); manifest сейчас **windows-amd64** → на Mac обычно SKIPPED |
| [#217](https://github.com/ca11mebaraka/jazz-scribe/pull/217) merged | ASR latency harness (`scripts/measure_asr_latency_windows.py` — Windows-first; на Mac только fixture/mock без `--field`) |
| [#220](https://github.com/ca11mebaraka/jazz-scribe/pull/220) merged | AudioWorklet PCM (`JAZZ_PCM_CAPTURER`) в `bridge/` |
| [#221](https://github.com/ca11mebaraka/jazz-scribe/pull/221) merged | Sync `docs/backlog.md` |
| [#222](https://github.com/ca11mebaraka/jazz-scribe/pull/222) merged | M1 closeout docs; issue #3 closed |
| [#223](https://github.com/ca11mebaraka/jazz-scribe/pull/223) merged | `/scribe start\|stop\|note` + manual notes (SaluteJazz chat) |
| [#232](https://github.com/ca11mebaraka/jazz-scribe/pull/232) merged | preflight loads `.env`; `live --mock` without `JAZZ_SDK_KEY` (WARN) |
| [#233](https://github.com/ca11mebaraka/jazz-scribe/pull/233) merged | release **0.1.34** |
| [#224](https://github.com/ca11mebaraka/jazz-scribe/pull/224) merged | `evals dashboard` (`cli.py` / `selftest/evals_dashboard.py`) |

### Ещё **не** в `main` (нужна ветка / PR)

| PR / ветка | Состояние | Зачем для приёмки |
|------------|-----------|-------------------|
| [#208](https://github.com/ca11mebaraka/jazz-scribe/pull/208) `cursor/macos-mvp-packaging-bcd-e3bc` | **open** | zip+shell, PBS 3.11.18 pin, freeze/constraints, `jazz-scribe.sh`, job `macOS ASR runtime (PBS 3.11)` |
| [#209](https://github.com/ca11mebaraka/jazz-scribe/pull/209) `cursor/macos-mvp-paths-ci-ed15` | **open** | darwin `~/Library/Application Support/jazz-scribe`, POSIX node/Chromium markers, job `Test macOS (macos-15)` |
| [#211](https://github.com/ca11mebaraka/jazz-scribe/pull/211) draft `macos/mvp-combined` | **open, НЕ МЕРЖИТЬ** | Интеграция #208+#209 (+ cherry-pick #212) для локальной сборки zip владельцем |

**Рекомендуемый checkout для P0 упаковки:** ветка `macos/mvp-combined` (codeload zip исходников) → `./scripts/package-macos.sh` на M3.  
Не трогать / не мержить draft #211 агентом.  
Короткий операторский чек-лист (готовые команды + CI artifact): [`docs/runbook/macos-acceptance-ru.md`](../runbook/macos-acceptance-ru.md) §«Быстрый чек-лист живой приёмки».

### Что уже доказано зелёным CI `macos-15` (не заменяет M3)

| Evidence | Run | Что доказано | Чего **нет** |
|----------|-----|--------------|--------------|
| PR #209 `Test macOS (macos-15)` | https://github.com/ca11mebaraka/jazz-scribe/actions/runs/48503090352 | unit pytest (~1351 pass) + bridge npm test на macos-15 | live join, RTF на M3, zip layout |
| PR #208 `macOS ASR runtime (PBS 3.11)` | https://github.com/ca11mebaraka/jazz-scribe/actions/runs/48490363848 | PBS 3.11.18 → `pip check` → import-smoke (faster_whisper/gigaam/torch…) → freeze 41 pin → Playwright chromium rev 1255 | полная `package-macos.sh`, Gatekeeper, live |
| draft #211 combined | https://github.com/ca11mebaraka/jazz-scribe/actions/runs/48512646961 | оба macos jobs + Windows-набор зелёные на интеграции | сборка zip / live на M3 |

---

## 1. Жёсткие правила

1. **Только синтетические аудиофикстуры** (корпус `smoke_ru`, mock/`--perfect-hyp`, встроенные selftest). **Не** использовать записи реальных встреч; **не** отправлять аудио/транскрипты в облако.
2. Секреты (`JAZZ_SDK_KEY`, API keys) — только `.env` / env; **не** в `acceptance-report.json`, `summary.md`, скриншоты, issue/PR comments.
3. Запрещено: `sudo`, `brew install`, system/`brew` Python, `pip install` в распакованный zip.
4. Python продукта: **только** `runtime/python/bin/python3` (PBS 3.11.x из pin).
5. Сбой классифицировать: `product_defect` | `environment` | `resource_limit` (или `null` при PASS/SKIPPED).

---

## 2. Схема `acceptance-report.json` (канон, ровно)

Общая с Windows-планом. В прогоне заполняйте поля; для этой платформы `"platform": "macos"`.

```json
{
  "schema": "acceptance-report-v1",
  "platform": "windows|macos",
  "base_ref": "",
  "commit": "",
  "version": "",
  "started_at": "",
  "finished_at": "",
  "cases": [
    {
      "id": "",
      "status": "PASS|FAIL|BLOCKED|SKIPPED",
      "failure_class": "product_defect|environment|resource_limit|null",
      "evidence": ["путь"],
      "notes": ""
    }
  ]
}
```

Каталог прогона (пример):

```text
~/jazz-scribe-acceptance/macos-<YYYYMMDD-HHMM>/
  acceptance-report.json
  summary.md
  logs/
  artifacts/
```

---

## 3. Протокол агента в цикле

1. Прочитать этот файл целиком; зафиксировать `uname -m` (`arm64`), `sw_vers`, commit/версию.
2. Выбрать базу: для кейсов с «Требует PR = main» — checkout `main@6ccb867` (или новее после `git fetch`); для упаковки/ASR-zip — `macos/mvp-combined` **или** локально собранный zip из неё.
3. Идти по матрице **по ID**; P0 → P1 → P2. `BLOCKED`, если нет требуемой ветки/PR или нет секрета для live (не ставить FAIL).
4. Каждую команду запускать **без** admin/brew/sudo; логировать stdout/stderr в `logs/<id>.log`.
5. Однозначный вердикт по критерию PASS/FAIL кейса; при FAIL — `failure_class`.
6. Обновить `acceptance-report.json` и краткий `summary.md` (таблица ID → status).
7. Передать координатору: путь к каталогу отчёта + count PASS/FAIL/BLOCKED/SKIPPED. **Не** вкладывать ключи.

---

## 4. Подготовка окружения (один раз)

```zsh
# Идентичность машины
uname -a
sw_vers
sysctl -n machdep.cpu.brand_string
sysctl -n hw.memsize   # ожидаемо ~24 GiB

# Рабочий каталог отчёта
ACC="$HOME/jazz-scribe-acceptance/macos-$(date +%Y%m%d-%H%M)"
mkdir -p "$ACC"/{logs,artifacts}
cd "$ACC"

# Исходники для сборки zip (упаковка НЕ в main)
# Вариант A — ветка интеграции (предпочтительно):
git clone --branch macos/mvp-combined --single-branch \
  https://github.com/ca11mebaraka/jazz-scribe.git src-mvp
# Вариант B — codeload:
# curl -fL -o src.zip https://github.com/ca11mebaraka/jazz-scribe/archive/refs/heads/macos/mvp-combined.zip

# База main (для кейсов без zip / сравнение self-check из исходников):
git clone --branch main --single-branch \
  https://github.com/ca11mebaraka/jazz-scribe.git src-main
cd src-main && git rev-parse HEAD   # ожидать 6ccb867… или новее; записать в report
```

Сборка zip (только на Darwin arm64, без brew):

```zsh
cd "$ACC/src-mvp"
./scripts/package-macos.sh
# → dist/jazz-scribe-0.1.34-macos-arm64.zip (версия из pyproject на ветке)
```

Распаковка продукта:

```zsh
mkdir -p "$HOME/Apps"
cd "$HOME/Apps"
unzip -o "$ACC/src-mvp/dist/jazz-scribe-"*-macos-arm64.zip
# имя каталога смотрите по содержимому zip
APP="$(echo "$HOME"/Apps/jazz-scribe-*-macos-arm64 | head -n1)"
cd "$APP"
chmod +x ./jazz-scribe.sh
xattr -dr com.apple.quarantine .
```

Опционально отдельный дом данных:

```zsh
export JAZZ_SCRIBE_HOME="$HOME/Library/Application Support/jazz-scribe"
mkdir -p "$JAZZ_SCRIBE_HOME"
```

---

## 5. Матрица кейсов

Легенда колонки **Требует PR/ветку**:
- `main` — код уже на `main` (`6ccb867` / 0.1.34+); zip-лаунчер всё равно может требовать #208 для `./jazz-scribe.sh`.
- `#208+#209` / `macos/mvp-combined` — нужен артефакт упаковки / darwin-пути.
- `live Mac` — нельзя закрыть CI macos-15.

### P0

#### MAC-P0-001 — Сборка zip без admin/brew
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | `package-macos.sh` собирает layout+zip на M3 |
| **Предусловия** | checkout `macos/mvp-combined` (или #208+#209); Darwin arm64; сеть для PBS/Node/wheels |
| **Шаги** | `cd src-mvp && ./scripts/package-macos.sh` |
| **Ожидание** | exit 0; есть `dist/jazz-scribe-<ver>-macos-arm64.zip`; внутри `runtime/python/bin/python3`, `runtime/node/bin/node`, `jazz-scribe.sh` |
| **PASS** | zip существует; `runtime/python/bin/python3 -V` → 3.11.x |
| **FAIL** | падение на brew/system python; отсутствие PBS; non-zero exit |
| **Артефакты** | `artifacts/package-macos.log`; путь к zip; `shasum -a 256` zip |
| **Требует PR/ветку** | `#208+#209` / `macos/mvp-combined` (не main) |

#### MAC-P0-002 — Распаковка + quarantine + лаунчер
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Запуск без admin после `xattr` |
| **Предусловия** | MAC-P0-001 PASS |
| **Шаги** | см. §4 распаковка; `chmod +x ./jazz-scribe.sh`; `xattr -dr com.apple.quarantine .`; `./jazz-scribe.sh --help` |
| **Ожидание** | help без traceback; нет запроса пароля sudo |
| **PASS** | exit 0; в help есть `--self-check` / `live` |
| **FAIL** | «повреждено» после xattr; нужен sudo |
| **Артефакты** | `logs/MAC-P0-002.log` |
| **Требует PR/ветку** | `#208` / `macos/mvp-combined` |

#### MAC-P0-003 — Целостность runtime (python / node / browser)
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Vendored пути на месте |
| **Предусловия** | распакованный zip |
| **Шаги** | |
```zsh
test -x "$APP/runtime/python/bin/python3"
"$APP/runtime/python/bin/python3" -V
test -x "$APP/runtime/node/bin/node"
"$APP/runtime/node/bin/node" -v
# Playwright Chromium под runtime/browser (PLAYWRIGHT_BROWSERS_PATH)
export PLAYWRIGHT_BROWSERS_PATH="$APP/runtime/browser"
find "$APP/runtime/browser" -iname '*Chromium*' -o -iname 'chrome' 2>/dev/null | head
```
| **Ожидание** | Python 3.11.x; Node есть; каталог browser не пуст (если сборка без `--skip-browser`) |
| **PASS** | все три runtime присутствуют |
| **FAIL** | отсутствует python/node; browser пуст при полной сборке |
| **Артефакты** | `artifacts/runtime-paths.txt` |
| **Требует PR/ветку** | `#208` / `macos/mvp-combined` |

#### MAC-P0-004 — `self-check` без ложного Windows WARN (#212)
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Нет WARN «лимит Windows (~260)» на darwin |
| **Предусловия** | zip (#208) **и** код с #212 (есть в `macos/mvp-combined` и в `main`) |
| **Шаги** | `cd "$APP" && ./jazz-scribe.sh --self-check 2>&1 \| tee "$ACC/logs/MAC-P0-004.log"` |
| **Ожидание** | exit 0; есть checks ASR/bridge; **нет** строки про лимит Windows ~260 |
| **PASS** | exit 0 **и** `! grep -E 'лимит Windows \(~260\)|Windows \(~260\)' log` |
| **FAIL** | FAIL в self-check **или** ложный Windows WARN |
| **Артефакты** | полный лог self-check; `VERSION` |
| **Требует PR/ветку** | zip: `#208`; логика WARN: **`main` (#212)** |

#### MAC-P0-005 — Переносимость папки + `JAZZ_SCRIBE_HOME`
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Каталог zip relocatable; отдельный home |
| **Предусловия** | MAC-P0-002 |
| **Шаги** | |
```zsh
mv "$APP" "$HOME/Apps/jazz-scribe-moved-$$"
APP2="$HOME/Apps/jazz-scribe-moved-$$"
export JAZZ_SCRIBE_HOME="$HOME/Library/Application Support/jazz-scribe"
mkdir -p "$JAZZ_SCRIBE_HOME"
cd "$APP2" && ./jazz-scribe.sh --self-check
# На ветке с #209 resolve_app_home(darwin) → Application Support при unset в коде;
# лаунчер по умолчанию ставит JAZZ_SCRIBE_HOME=$ROOT — явно задаём Application Support.
```
| **Ожидание** | self-check OK после move; запись в `JAZZ_SCRIBE_HOME` возможна |
| **PASS** | exit 0 после move; `test -d "$JAZZ_SCRIBE_HOME"` |
| **FAIL** | абсолютные пути ломают запуск после move |
| **Артефакты** | лог; `echo $JAZZ_SCRIBE_HOME` |
| **Требует PR/ветку** | `#208+#209` / `macos/mvp-combined` (darwin default path — **#209**, не main) |

#### MAC-P0-006 — Offline mock selftest (синтетика)
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Лаунчер+CLI без моделей |
| **Предусловия** | zip |
| **Шаги** | `./jazz-scribe.sh selftest --mode offline --perfect-hyp --corpus smoke_ru --asr mock` |
| **Ожидание** | exit 0; отчёт создан |
| **PASS** | exit 0; есть selftest report |
| **FAIL** | traceback / missing python |
| **Артефакты** | путь к `selftest-report.md` / JSON |
| **Требует PR/ветку** | `#208` / `macos/mvp-combined` |

#### MAC-P0-007 — Import-smoke ASR stack (faster-whisper + GigaAM)
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Импорты ASR в PBS runtime |
| **Предусловия** | zip с pip-установленным freeze |
| **Шаги** | |
```zsh
"$APP/runtime/python/bin/python3" - <<'PY'
import faster_whisper, ctranslate2, torch, numpy, onnxruntime, av
import gigaam
print("faster_whisper", faster_whisper.__version__)
print("torch", torch.__version__)
print("gigaam=ok")
PY
```
| **Ожидание** | печать версий без ImportError (как CI import-smoke) |
| **PASS** | exit 0 |
| **FAIL** | ImportError / crash |
| **Артефакты** | `logs/MAC-P0-007.log` |
| **Требует PR/ветку** | `#208` / `macos/mvp-combined` (CI уже зелёный; на M3 — повтор) |

#### MAC-P0-008 — `fetch-models` + offline ASR `smoke_ru`
| | |
|--|--|
| **Приоритет** | P0 |
| **Цель** | Реальная ASR на синтетическом корпусе |
| **Предусловия** | сеть; zip; диск |
| **Шаги** | |
```zsh
./jazz-scribe.sh --fetch-models --profile balanced
./jazz-scribe.sh selftest --mode offline --asr auto --asr-profile balanced --corpus smoke_ru
```
| **Ожидание** | гипотезы ASR; exit 0 (или явный продуктовый порог WER в отчёте) |
| **PASS** | exit 0; отчёт с непустыми hypotheses |
| **FAIL** | «нет движка» после fetch; зависание без прогресса >30 мин на smoke |
| **Артефакты** | selftest report; `peak_rss_mb` если есть |
| **Требует PR/ветку** | `#208` / `macos/mvp-combined` + **live Mac** |

### P1

#### MAC-P1-001 — RTF probe (preflight)
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | Зафиксировать RTF на M3 24 ГБ |
| **Предусловия** | модели скачаны |
| **Шаги** | `./jazz-scribe.sh preflight --no-network --asr auto --asr-profile balanced` |
| **Ожидание** | строка `rtf=…`; WARN если RTF>0.7 — зафиксировать, не = FAIL zip |
| **PASS** | есть числовой `rtf=`; exit 0 или только WARN |
| **FAIL** | нет asr_probe без `--no-asr-probe`; crash |
| **Артефакты** | лог; значение rtf в notes |
| **Требует PR/ветку** | `#208` + **live Mac** (CI import ≠ RTF на M3) |

#### MAC-P1-002 — Память / температура при длительном offline
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | resource_limit vs product_defect |
| **Предусловия** | MAC-P0-008 |
| **Шаги** | Повтор `selftest` / длинный corpus при наличии синтетики; параллельно Activity Monitor / `sudo`-free `memory_pressure`; отметить троттлинг (если доступно без admin) |
| **Ожидание** | нет OOM kill; зафиксировать peak RSS |
| **PASS** | завершение без OOM; notes с RSS |
| **FAIL** | OOM / принудительное завершение системой → чаще `resource_limit` |
| **Артефакты** | RSS notes; лог |
| **Требует PR/ветку** | `#208` + **live Mac** |

#### MAC-P1-003 — Разрешения микрофон / запись экрана + короткий live (SaluteJazz)
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | TCC + join **SaluteJazz** комнаты (только этот продукт) |
| **Предусловия** | `JAZZ_SDK_KEY` в `.env` (не в отчёт); invite `JAZZ_ROOM_URL` вида `https://salutejazz.ru/calls/…?psw=…`; см. `docs/live-operator-runbook-ru.md`, `bridge/src/sdk_session.mjs` |
| **Шаги** | |
```zsh
cp -n .env.example .env   # JAZZ_SDK_KEY / JAZZ_ROOM_URL — вручную вне чата
./jazz-scribe.sh doctor
./jazz-scribe.sh preflight --asr auto --asr-profile balanced
# Владелец подтверждает диалоги macOS (Microphone / Screen Recording) для Terminal/Chromium
./jazz-scribe.sh live --asr auto --asr-profile balanced --no-ask-url --room-url "$JAZZ_ROOM_URL"
# 1–2 мин речи → Ctrl+C
```
| **Ожидание** | join SaluteJazz; non-silent PCM; `meetings/…`; лог `logs/bridge-<session>.log` |
| **PASS** | есть meeting folder + transcript/protocol **без** утечки ключа в лог |
| **FAIL** | мгновенный exit; Chromium не стартует при полном zip; отказ TCC без обхода → `environment` |
| **Артефакты** | хвост `logs/bridge-*.log` с вымаранным `psw=`; **без** ключа |
| **Требует PR/ветку** | `#208+#209` + **live Mac** (+ AudioWorklet код уже в **`main`/#220**, но нужен zip/runtime) |

#### MAC-P1-004 — Portable Node path в live/preflight
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | Используется `runtime/node/bin/node`, не system |
| **Предусловия** | zip |
| **Шаги** | `./jazz-scribe.sh doctor --no-network`; убедиться в сообщении/пути portable node; `which` внутри лаунчера через PATH prefix |
| **Ожидание** | PATH начинается с `…/runtime/python/bin` и `…/runtime/node/bin` (см. `jazz-scribe.sh`) |
| **PASS** | doctor/self-check OK; node path под `$APP/runtime/node` |
| **FAIL** | требует system node при наличии runtime/node |
| **Артефакты** | лог doctor |
| **Требует PR/ветку** | `#208+#209` / `macos/mvp-combined` |

#### MAC-P1-005 — AudioWorklet путь (код на main)
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | `JAZZ_PCM_CAPTURER=auto` не падает; при live — worklet или явный fallback |
| **Предусловия** | live возможен; код #220 в сборке (combined = main tip на момент сборки ветки **может отставать** — проверить наличие `pcm_worklet` / env в checkout) |
| **Шаги** | `export JAZZ_PCM_CAPTURER=auto`; короткий **SaluteJazz** `live` (см. MAC-P1-003) или bridge unit на ветке с `bridge/src/pcm_worklet_core.mjs`; при невозможности live — `SKIPPED` |
| **Ожидание** | нет hard-crash; warning при fallback на ScriptProcessor допустим |
| **PASS** | сессия без crash capturer |
| **FAIL** | crash при auto; hard-fail в режиме worklet без причины |
| **Артефакты** | bridge log excerpt |
| **Требует PR/ветку** | код: **`main` (#220)**; executable zip: `#208+#209` (пересобрать combined после rebase на новый main) |

#### MAC-P1-006 — `/scribe` chat smoke (код на main)
| | |
|--|--|
| **Приоритет** | P1 |
| **Цель** | Команды #223 в **SaluteJazz** chat |
| **Предусловия** | live SaluteJazz + SDK; ключ в .env; `JAZZ_CHAT_ENABLED` не `0` |
| **Шаги** | В чате комнаты SaluteJazz: `/scribe note test-acceptance` (от разрешённого участника); проверить `manual_notes.jsonl` / секцию protocol (`src/jazz_scribe/scribe_commands.py`) |
| **Ожидание** | note в артефактах встречи; секреты не утекли |
| **PASS** | note видна в protocol/manual_notes |
| **FAIL** | команда игнорируется при включённом чате без ACL-причины |
| **Артефакты** | фрагмент protocol **без** PII сверх синтетики |
| **Требует PR/ветку** | код: **`main` (#223)**; runtime zip: `#208` (+ актуальный combined) |

### P2

#### MAC-P2-001 — Ollama portable status (код на main; asset Windows)
| | |
|--|--|
| **Приоритет** | P2 |
| **Цель** | CLI `llm ollama-*` без admin; честный SKIP на darwin |
| **Предусловия** | `#215` на main; `packaging/ollama.manifest.json` → `"platform": "windows-amd64"` (darwin asset **нет**) |
| **Шаги** | |
```zsh
./jazz-scribe.sh llm ollama-status
# ollama-install на Mac ожидаемо неприменим, пока manifest не заведёт darwin pin
```
| **Ожидание** | status без sudo; install → `SKIPPED`/`BLOCKED` с notes про windows-only manifest |
| **PASS** | нет sudo; поведение соответствует manifest |
| **FAIL** | требует admin; падение без сообщения |
| **Артефакты** | лог |
| **Требует PR/ветку** | **`main` (#215)**; zip опционален |

#### MAC-P2-002 — ASR latency harness (Windows-first; Mac optional)
| | |
|--|--|
| **Приоритет** | P2 |
| **Цель** | Fixture/mock прогон `measure_asr_latency` без field measured |
| **Предусловия** | код на main; синтетические фикстуры; runbook `docs/runbook/asr-latency-windows-ru.md` |
| **Шаги** | |
```zsh
# Официальные обёртки — Windows (.cmd/.ps1). На Mac — Python entrypoint:
PYTHONPATH=src "$APP/runtime/python/bin/python3" scripts/measure_asr_latency_windows.py \
  --run-kind ci_mock --max-segments 4
# НЕ передавать --field (measured только для Windows field laptop)
```
| **Ожидание** | report.json; `measured=false` для mock |
| **PASS** | exit 0; mock ≠ measured |
| **FAIL** | crash; `measured=true` на mock |
| **Артефакты** | report.json |
| **Требует PR/ветку** | **`main` (#217)** |

#### MAC-P2-003 — Eval dashboard
| | |
|--|--|
| **Приоритет** | P2 |
| **Цель** | `evals dashboard` строит index.html (`cli.py` / `selftest/evals_dashboard.py`) |
| **Предусловия** | tip `main` (#224); исходники или zip с CLI |
| **Шаги** | |
```zsh
# history: скопировать tests/fixtures/evals_dashboard/runs.jsonl → $DIR/history/runs.jsonl
python -m jazz_scribe evals dashboard --evals-dir "$DIR" --out-dir /tmp/dash --limit 50
# при zip: ./jazz-scribe.sh evals dashboard --evals-dir "$DIR" --out-dir /tmp/dash --limit 50
```
| **Ожидание** | `index.html` + `summary.md` |
| **PASS** | файлы созданы; synthetic badges честные |
| **FAIL** | crash / XSS raw |
| **Артефакты** | путь к out-dir |
| **Требует PR/ветку** | **`main` (#224)** |

#### MAC-P2-004 — Freeze verify против etalon
| | |
|--|--|
| **Приоритет** | P2 |
| **Цель** | Совпадение pip freeze с `requirements/macos-freeze.txt` |
| **Предусловия** | zip + исходники ветки `#208` / `macos/mvp-combined` (`scripts/verify_macos_freeze.py`) |
| **Шаги** | |
```zsh
"$APP/runtime/python/bin/python3" -m pip freeze > /tmp/macos-actual-freeze.txt
"$APP/runtime/python/bin/python3" scripts/verify_macos_freeze.py \
  --etalon requirements/macos-freeze.txt \
  --actual /tmp/macos-actual-freeze.txt
```
| **Ожидание** | OK как в CI job `macOS ASR runtime (PBS 3.11)` |
| **PASS** | verify OK |
| **FAIL** | drift pin |
| **Артефакты** | freeze diff |
| **Требует PR/ветку** | `#208` / `macos/mvp-combined` (**не** main) |

---

## 6. Сводка кейсов и блокировки

| Приоритет | Кол-во | IDs |
|-----------|--------|-----|
| P0 | **8** | MAC-P0-001 … MAC-P0-008 |
| P1 | **6** | MAC-P1-001 … MAC-P1-006 |
| P2 | **4** | MAC-P2-001 … MAC-P2-004 |
| **Всего** | **18** | |

### Заблокированы до мержа / сборки открытых PR

| Блокер | Какие кейсы |
|--------|-------------|
| `#208` / `#209` не в `main` (нужен `macos/mvp-combined` или локальный merge) | **все P0**, MAC-P1-001…004, MAC-P2-004; частично P1-005/006 (нужен zip с актуальным bridge) |
| Draft `#211` не мержить | не блокер выполнения: ветка для сборки OK |
| Нет живого Mac / SDK key | MAC-P0-008 (частично), MAC-P1-001…003, 005–006 → `BLOCKED`/`SKIPPED` |

### Уже можно готовить на `main` без macOS zip

- Документация/код: #212, #215, #217, #220, #222, #223, #224, #232 (unit/CLI из исходников).
- Полноценная клиентская приёмка zip+shell на M3 — **только** после артефакта из #208+#209.

---

## 7. Шаблон `summary.md`

```markdown
# macOS acceptance summary

- machine: MacBook Air M3, 24 GB, arm64
- base_ref / commit / version:
- zip source branch:
- PASS / FAIL / BLOCKED / SKIPPED:
- rtf / peak_rss (if measured):
- blockers:
- secrets: none in this report
```

---

## 8. Связанные документы

**На `main`:**
- `docs/live-operator-runbook-ru.md` — живой оператор SaluteJazz  
- `docs/runbook/asr-latency-windows-ru.md` — latency harness (#217)  
- `bridge/src/sdk_session.mjs`, `bridge/src/pcm_worklet_core.mjs`, `src/jazz_scribe/live.py`, `src/jazz_scribe/cli.py`

**Только ветки #208 / #209 / `macos/mvp-combined` (не main):**
- `docs/runbook/macos-acceptance-ru.md`, `README-macos.md`, `packaging/README-macos.txt`  
- `jazz-scribe.sh`, `scripts/package-macos.sh`, `scripts/bootstrap-macos-pbs.sh`  
- `docs/design/macos-mvp-packaging-ru.md`, `docs/design/macos-mvp-part-a-paths-ci-ru.md`  
- Пины: `packaging/macos-python-build-standalone.pin`, `requirements/macos-freeze.txt`, `scripts/verify_macos_freeze.py`
