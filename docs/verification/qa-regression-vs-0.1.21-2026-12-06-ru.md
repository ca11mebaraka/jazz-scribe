# Регрессия main vs v0.1.21 (раунд 9, 2026-12-06)

Сверка качества **main** (замер на `eb99fe0`; tip после rebase включает protocol round 8 / live wave11) против annotated tag **v0.1.21** (`c626192`) в двух git worktree. Общие входы: golden-протоколы, SOVA n=80 на GigaAM, mock-встреча, offline selftest (`smoke_ru` / `meeting_ru`). Сырые JSON: [`regression-vs-0.1.21-2026-12-06/`](./regression-vs-0.1.21-2026-12-06/).

Допуск: хуже 0.1.21 по WER/CER/F1 или формату артефактов → bisect. **Bisect не потребовался**: ни один срез не ухудшился за допуск.

## Таблица метрика / 0.1.21 / main / вердикт

| Метрика | 0.1.21 | main | Вердикт |
|---------|--------|------|---------|
| SOVA80 GigaAM WER | 0.141 | 0.083 | лучше |
| SOVA80 GigaAM CER | 0.090 | 0.039 | лучше |
| SOVA80 attribution gate | fail 0.925 | pass (≥0.95) | лучше |
| SOVA80 remote_max_rms | fail (0.0) | fail (0.0) | паритет (общий гейт, не регрессия) |
| SOVA80 wall / peak RSS | 23.8 с / ~2.05 GiB | 28.1 с / ~2.06 GiB | паритет (+~18% wall, RSS ≈) |
| Selftest smoke_ru WER/CER | 0 / 0 | 0 / 0 | паритет |
| Selftest meeting_ru WER/CER | 0 / 0 | 0 / 0 | паритет |
| Protocol g01 action_f1 | 0.67 | 1.0 | лучше |
| Protocol g03 action_f1 | 0.5 | 1.0 | лучше |
| Protocol suite floors (dev_easy / test) | — | 1.0 / 0.94 F1 | ок (после hotfix g12) |
| Mock simulate артефакты | 9 файлов core | те же 9 + расширенный `run_meta` | паритет (additive meta) |
| Mock protocol_n_actions | 1 | 1 | паритет |
| Data compat: open+protocol 0.1.21 dir | — | rc=0 | ок |
| Data compat: simulate resume same id | — | transcript 5→10, rc=0 | ок |
| CLI removed flags | — | **0** | ок |
| CLI removed subcommands | — | **0** | ок |

## CLI: `--help` и cli-reference

- **Удалённых / переименованных флагов нет.** Все флаги 0.1.21 сохранены.
- Новые подкоманды на main: `doctor`, `completion`, `glossary`, `stress-sim`, `long-meeting-sim`, `contention-sim`, `resilience-load`.
- Новые флаги (additive): `--debug` (root); у `live`/`selftest`/`simulate` — `--glossary-file`, `--asr-glossary-fuzzy`, `--participants`, `--participants-file`; у `doctor` — `--app-home`, `--json`, `--min-free-mb`, `--no-network`.
- **Deprecation-путь не нужен**: старые имена не сняты и не переименованы; скрипты 0.1.21 должны работать как раньше.
- `docs/cli-reference-ru.md` появился после 0.1.21 (в теге отсутствовал); сверка docs↔`--help` покрыта `tests/test_docs_consistency_round6.py`.

## Совместимость данных

Каталог встречи, собранный 0.1.21 (mock simulate):

1. `protocol` по пути и по `--meeting-id` — успех, `protocol.md` переписан.
2. Повторный `simulate` с тем же id — дописывает transcript (5→10 строк), не ломает структуру.
3. Core-файлы (`transcript.*`, `protocol.*`, `events.jsonl`, `chat.*`, `participants.json`, `run_meta.json`) на месте; `run_meta` на main дополняется полями очереди/RSS/timeouts (обратно совместимо для читателей 0.1.21).

## CI вокруг замера

На `eb99fe0` (база Round 8 core/CLI) Test 3.11/3.12/3.13 были **красными** (Lint/pwsh — зелёные). Пока шёл Round 9, в main влились:

| Коммит / смена | Что закрыло |
|----------------|-------------|
| `4348949` Protocol golden round 8 | heldout→test splits, oral/deadline polish (g12 F1=1.0), suite floors |
| `5a76e64` live wave11 | tip на момент rebase Round 9 |

Остаточный hotfix этого раунда (ядро/CLI): `test_live_documents_auto_default_and_fuzzy` — сверка engines в `--help` через flatten whitespace (argparse wrap). Владелец: **core/CLI**. Protocol-реды на `eb99fe0` — владельцу **protocol** (уже закрыто round 8).

## Риски для релиза 0.1.22

1. **CI tip**: `eb99fe0` был красный на Test; protocol round 8 + этот hotfix должны дать зелёный tip — проверять **по SHA пуша**, не по имени ветки.
2. **SOVA `remote_max_rms`**: обе версии падают на нулевом RMS (общий гейт/фикстура), маскирует pass/fail корпуса — починить гейт или фикстуру до релизного чеклиста ASR.
3. **Wall-time SOVA**: main ~+18% на n=80 при лучшем WER — не блокер, но следить за RTF на полном корпусе.
4. **Расширенный `run_meta`**: внешние парсеры, ожидающие фиксированный набор ключей, могут удивиться (additive only).
5. **Новые CLI-команды** без deprecation старых — риск только для доков/обучения; старые скрипты безопасны.
6. **Protocol oral/deadline polish**: эвристики чувствительны к формулировкам («к N» vs «к договору») — держать golden g12 и suite floors в CI.
7. **VERSION** всё ещё `0.1.21` до bump — не путать с кандидатом Unreleased 0.1.22.

## Вердикт

**Main не хуже 0.1.21** по WER/CER/F1, артефактам и data-compat; CLI обратно совместим (только additive). Регрессионный bisect не запускался. Красные Test на `eb99fe0` закрыты protocol round 8 + мелким hotfix help-wrap в этом раунде.
