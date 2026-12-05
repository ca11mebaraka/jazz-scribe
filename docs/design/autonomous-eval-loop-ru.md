# Дизайн: автономный цикл оценки ASR (eval loop)

Дата: 2026-12-05 (Europe/Moscow).  
Статус: **design** (код — отдельными PR; релиз **≥ v0.1.17** после значимого набора).  
Dashboard: [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108).  
Опора: [`selftest-ru.md`](selftest-ru.md), `selftest/{corpus,scorer,offline,live,thresholds,tts}`, CI offline smoke, live selftest.

## 1. Цель

Непрерывно гонять offline-ASR и smoke live-selftest, писать историю метрик, сравнивать с baseline, поднимать сложность фикстур по мере стабильного прохождения и предлагать безопасные улучшения параметров (hillclimb → PR). Без Projects/кастомных меток: один GitHub Issue «Eval loop dashboard» + `docs/backlog.md`. Секреты только в env/Actions Secrets.

## 2. Лестница фикстур (tiers)

Расширяем существующие корпуса (`smoke_ru`, `multi_speaker_ru`, `meeting_ru`), не ломая схему JSON.

| Tier | Смысл | Примеры тегов | Старт |
|------|--------|---------------|--------|
| **T0** | Чистая речь, 1 спикер, короткие фразы | `clean`, `short` | текущий `smoke_ru` |
| **T1** | Длиннее реплики, числа/даты/имена | `numbers`, `names`, `dates` | расширить meeting |
| **T2** | Термины ИТ/джаза, аббревиатуры, EN-вкрапления | `it`, `jazz`, `abbr`, `code_switch` | новые utterances |
| **T3** | Быстрая речь, разные голоса/скорости TTS | `fast`, `voice_a/b`, `rate` | локальный TTS |
| **T4** | Шум, перебивания, 2 спикера | `noise`, `overlap`, `two_spk` | `multi_speaker_ru` + noise |
| **T5** | Реальная разговорная RU речь (external) | `real`, `sova`, `external` | SOVA RuDevices subset (`evals fetch-corpus sova`) |

Каждая фикстура/utterance: эталонный текст + метаданные `tier`, `tags[]`, `max_wer` / `max_cer` (или наследование от tier×ASR-profile). Аудио: packaged WAV / локальный TTS (по умолчанию); облачный TTS — только явный opt-in. Golden-набор (замороженный subset T0–T1) не меняется без отдельного PR с пометкой. T5: аудио в app-home cache, в git только манифест (`evals/corpora/sova_rudevices/`).

## 3. Раннер и CI

CLI: `jazz-scribe evals loop` / `status` / `hillclimb` (`loop --analyze` — promote/rollback).

1. Offline ASR по выбранным фикстурам (все tiers ≤ целевого; smoke = T0).
2. Live selftest — только smoke (`smoke_ru`), если есть секреты; иначе skip с пометкой в отчёте.
3. Метрики: WER, CER, RTF, queue lag, audio loss, latency p50/p95, peak RAM (где доступно), срез по tier/тегам/профилю модели.
4. Артефакты: `evals/history/<run_id>.jsonl` (или append в `evals/history/runs.jsonl`) + `evals/reports/<run_id>.md`; в Actions — upload artifacts.
5. Состояние адаптивности: `evals/state.json` в репозитории (`target_tier`, `streak_pass`, `thresholds`, `last_run_id`).

**Разделение нагрузки:**

| Режим | Когда | Модель | Объём |
|-------|--------|--------|--------|
| **Smoke** | каждый PR (CI Test) | mock / perfect-hyp или small | T0, без live |
| **Nightly full** | schedule + `workflow_dispatch` | small/balanced по ресурсу runner | tiers ≤ target; live smoke при секретах |
| **Local deep** | разработчик / агент | профиль заказчика | полный набор + опциональный live |

Таймауты и лимиты RAM жёстко задаются в workflow; при OOM/timeout — fail с классификацией `infra`, не `quality`.

## 4. Анализ и адаптация

После прогона:

- Diff vs baseline (`evals/baselines/<profile>.json`) и vs N предыдущих runs.
- Регрессия: WER/CER хуже порога delta **или** fail на golden.
- Топ худших фикстур + классы ошибок (подстановки / числа / имена / пропуски) — эвристики поверх align из `scorer`.
- Гипотезы одной строкой на класс («numbers → initial_prompt словарь дат»).

**Promote / rollback** (`evals/state.json`):

- Promote: tier T проходит порог **N** успешных nightly подряд → `target_tier = T+1`, ужесточить пороги на T.
- Rollback: регрессия на golden или fail целевого tier → откат tier/порогов на предыдущее состояние + запись в history.
- N и deltas — в `config/evals.toml` (не хардкод в коде).

## 5. Hillclimb (автотюнинг) с защитой

Отдельный режим `evals hillclimb` (не в PR smoke):

- Один рычаг за раз из белого списка: VAD-пороги, chunking, beam / `initial_prompt` / словарь терминов, ASR profile, лёгкая постобработка текста.
- Сетка на offline-фикстурах ≤ target tier; метрика — primary WER на golden + secondary на полном наборе.
- Победитель → **черновик PR** с таблицей до/после, ссылкой на run ids, флагом «меняет ли дефолт заказчика».
- Мерж только если: улучшение ≥ порога значимости, **нет** регрессии на golden, CI зелёный, без новых облачных зависимостей по умолчанию.
- Агент/Actions **не** мержит сам без явной политики владельца; default = open PR + dashboard comment.

## 6. Отчётность

- Каждый nightly: обновить тело (или комментарий владельца, если App 403) Issue **«Eval loop dashboard»** — краткая таблица tiers, streak, top regressions, ссылки на artifacts. Без секретов/путей с ключами.
- Строка в `docs/backlog.md` (In progress / Done) на эпик.
- User-guide + `docs/testing.md`: как запустить smoke/nightly/hillclimb локально.

## 7. План PR (без bump версии до готовности)

| PR | Содержание |
|----|------------|
| **A** | Этот дизайн + skeleton `evals/` + Issue dashboard + backlog |
| **B** | Фикстуры tiers/теги/пороги + расширение corpus schema + unit-тесты метаданных |
| **C** | Раннер `evals loop` + history/report writers + GHA smoke/nightly stubs |
| **D** | Анализ baseline/regressions + promote/rollback + тесты |
| **E** | Hillclimb one-lever + PR template table; docs user-guide |

Релиз **v0.1.17+** — когда A–D (или A–E) на `main` и nightly стабилен; согласовать отдельно.

## 8. Нефункциональные ограничения

- Windows no-admin и портативный zip остаются первичным UX; evals — dev/CI путь.
- Локальный faster-whisper / fixture TTS в приоритете; облако не default.
- История jsonl может быть большой — в git только state + последние summaries; полные runs — Actions artifacts (или `evals/history/` с `.gitignore` на сырые, commit summaries).
- Privacy: эталоны без ПДн (как текущие корпуса).
