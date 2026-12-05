# Roadmap: качество ASR (локальный CPU)

Дата: 2026-12-05 (Europe/Moscow).  
Статус: **design + offline measurements** (продуктовый код не меняли).  
Релиз опоры: **v0.1.18** / baseline **v0.1.17**.  
Эпик: [#108](https://github.com/ca11mebaraka/jazz-scribe/issues/108).  
Опора: [`autonomous-eval-loop-ru.md`](autonomous-eval-loop-ru.md), [`evals-baseline-0.1.17-ru.md`](../verification/evals-baseline-0.1.17-ru.md), [`evals/baselines/balanced-t0-t2-0.1.17.json`](../../evals/baselines/balanced-t0-t2-0.1.17.json).  
Измерения: [`docs/verification/asr-quality-candidates-2026-12-05/`](../verification/asr-quality-candidates-2026-12-05/) (`summary.json` + per-candidate JSON с hyp).

Оборудование заказчика: **Ryzen 7 3700X, без GPU**. Приоритет — локальные решения; облако опционально. Диаризация **вне scope** продукта (уже per-participant PCM).

## 1. Где теряется качество (по корпусам)

Baseline v0.1.17 (faster-whisper **medium**, `--asr-low-memory`, T0–T2):

| Corpus | Tier | WER | Главный вклад ошибок |
|--------|------|-----|----------------------|
| `smoke_ru` | T0 golden | 0.182 (пересчёт 2026-12-05 на cloud: **0.091**) | Продуктовые термины (`Салют Джаз`→`Salute Jazz`); цифры vs слова дат (`пятнадцатое`↔`15`) |
| `meeting_ru` | T1 golden | 0.484 (пересчёт **0.452**) | Числа/даты (слова↔цифры), EN/IT-термины (`faster-whisper`→`фаспорта`), имена в целом держатся |
| `hard_terms_ru` | T2 | 0.940 (пересчёт **0.920**) | Code-switch + аббревиатуры на synthetic TTS; часто phoneme-garbage / пустые hyp |
| `fast_speech_ru` | T3 (вне baseline) | **1.000** | Усечения и `empty_hyp` (VAD/postprocess / TTS −s 220) |

### 1.1 Типы ошибок с примерами (medium, этот прогон)

Артефакт: [`fw-medium-balanced.json`](../verification/asr-quality-candidates-2026-12-05/fw-medium-balanced.json).

**Термины / code-switch**

- REF `…интеграции с Салют Джаз.` → HYP `…с Salute Jazz.` (`smoke_ru/s3`)
- REF `…профиль balanced для faster-whisper на CPU.` → HYP `…профиль баланса для фаспорта на CPU.` (`meeting_ru/m2`)
- REF `…СалютДжаз, jazz-scribe, GigaAM, Whisper.` → HYP `…Salute Jazz, Jazz Scribe, Jigga A.M., Whisper.` (`meeting_ru/m5`)

**Числа / даты (часто «ложный» WER)**

- REF `…срок — пятнадцатое декабря.` → HYP `…срок 15 декабря.` (`smoke_ru/s4`) — смысл верный, токены другие
- REF `…тридцать первого декабря две тысячи двадцать шестого года.` → HYP `…31 декабря 2026 года.` (`meeting_ru/m4`)
- REF `…сорок два участника, девятьсот восемьдесят семь минут, версия ноль один девять.` → HYP `…42 участника, 987 минут, версия 019.` (`meeting_ru/m6`)

**Имена** — на T0–T1 в основном стабильны (`Иван Петров`, `Анна Сидорова`).

**Быстрая речь / VAD / постфильтр**

- `fast_speech_ru/f2`: HYP `''` при ненулевой энергии WAV → класс `empty_hyp` (пороги `no_speech` / `clean_asr_text`, не «тишина в файле»).
- `fast_speech_ru/f1`: REF длинная реплика → HYP `Кратка по статус` (truncation).

**Склейка чанков (live, не offline WAV)**

Live smoke [`smoke_ru-balanced.json`](../verification/selftest-live-smoke-2026-12-05/smoke_ru-balanced.json): границы реплик «плывут» —

- s1 hyp захватывает начало s2 (`…начинаем встречу сегодня обсуждаем`);
- s2 hyp — хвост чужой реплики; s3 пустой; кусок s3 всплывает в s4 (`салют жаз ответственный…`).

Итог: offline WER недооценивает live-ошибки склейки/атрибуции сегментов; для цикла обязателен live smoke на golden.

**Жёсткий жаргон на espeak**

- `hard_terms_ru/h1` medium: почти послоговой мусор (`В моем, сей, ай, ны, гит…`) — смесь слабого TTS и EN-токенов; не infra gap.

## 2. Кандидаты: ожидание → измерение → цена на Ryzen 7 3700X

Хост измерений: Linux cloud **4 vCPU**, CPU-only. Оценка RTF на 3700X (8c/16t): **≈0.55–0.70×** от RTF ниже (больше потоков CTranslate2/ONNX). Память — того же порядка.  
`ΔWER` ниже — относительно **пересчёта medium** этого прогона (не v0.1.17), чтобы сравнивать apple-to-apple.

| # | Кандидат | smoke | meeting | hard | fast | RTF (smoke / meeting) | Peak RSS | Риск | Как в цикле |
|---|----------|------:|--------:|-----:|-----:|-----------------------|---------:|------|-------------|
| B | **medium balanced** (опора) | 0.091 | 0.452 | 0.920 | 1.000 | 0.57 / 0.42 | ~3.9 ГБ | — | `evals loop --max-tier 3 --no-perfect-hyp --asr faster_whisper --asr-model medium --analyze` |
| 1 | **Нормализация чисел/дат** (post, dual-norm ref+hyp) | 0.061 | **0.275** | n/a* | ~0.97 | ≈0 (CPU) | 0 | Нужна политика «цифры vs слова» в протоколе | Scorer/normalize + golden; hillclimb lever |
| 2 | **Расширенный словарь замен** (EN/RU формы на hyp) | 0.091 | **0.290** | **0.800** | 1.000 | ≈0 | 0 | Ложные замены | `evals hillclimb --lever glossary_hotwords` + расширить карту |
| 3 | **initial_prompt + glossary** | **0.394**↓ | **0.355** | **0.700** | 1.000 | 1.12 / 0.34 | ~medium | Регресс golden smoke (пустые/усечённые hyp) | Только с guard на golden; короткий glossary |
| 4 | **beam=1** (medium) | 0.091 | 0.452 | 0.920 | 1.000 | **0.41 / 0.29** | ~3.3 ГБ | На сложных фразах может просесть (здесь нет) | One-lever hillclimb decode |
| 5 | **small / fast** | **0.061** | 0.516 | 0.940 | 1.000 | **0.16 / 0.12** | ~1.5–3 ГБ† | Хуже meeting | Профиль `fast` / N-speaker |
| 6 | **GigaAM onnx RNNT** | **0.061** | 0.500 | 1.000 | 1.000 | **0.04 / 0.03** | ~4 ГБ‡ | Слаб на EN-жаргоне/espeak; optional install | `engine=gigaam` / onnx-asr в local deep |
| 7 | **large-v3-turbo** | 0.182 | 0.548 | 1.000 | 1.000 | 0.54 / 0.37 | **~5.2 ГБ** | Хуже medium на этих фикстурах; EN-галлюцинации (`Stephen`, `Cameraman`) | Не поднимать как quality-default без новых данных |
| 8 | **vad_filter=off** | 0.303 | 0.597 | 0.840 | 1.000 | 0.41 / 0.32 | ~3.9 ГБ | Хуже почти везде; leak `initial_prompt` в hyp | Не трогать без новой гипотезы |
| 9 | **loose no_speech=0.4** | 0.091 | 0.548 | 0.940 | 1.000 | 0.44 / 0.67 | ~4.0 ГБ | Meeting хуже | Точечно для T3 empty_hyp |
| 10 | **condition_on_previous_text** | 0.091 | 0.468 | 0.920 | 1.000 | 0.44 / 0.32 | ~4.0 ГБ | Слабый эффект offline | Имеет смысл в live chunking |
| 11 | Простой glossary post (только RU keys) | 0.091 | 0.452 | 0.920 | 1.000 | 0 | 0 | Не попал в фактические hyp-формы | Расширять карту (см. #2) |
| 12 | **distil-whisper / large-v3 full** | — | — | — | — | distil быстрее turbo; large-v3 тяжелее | distil ~1–2 ГБ; large ≫5 ГБ | Не измерено здесь | Local deep после glossary/normalize |
| 13 | **Ollama LLM-коррекция** | — | — | — | — | +latency LLM | +RAM модели | Галлюцинации фактов/имён | Opt-in post; только после детерминированных рычагов |
| 14 | **Диаризация** | — | — | — | — | — | — | Не нужна: треки уже разделены | Вне roadmap качества текста |

\* hard_terms dual-number-norm искажает WER (нет чисел в эталоне) — не использовать как primary.  
† Peak RSS в процессе после предыдущих загрузок завышен; изолированно small ≈1.5 ГБ (bench #22).  
‡ GigaAM RSS в том же процессе после Whisper — верхняя оценка.

Сырые отчёты: [`summary.json`](../verification/asr-quality-candidates-2026-12-05/summary.json).

### 2.1 Оценка «выигрыш / цена» (для 3700X)

| Ранг | Эксперимент | Выигрыш | Цена | Вердикт |
|------|-------------|---------|------|---------|
| **A** | Нормализация чисел/дат (+ согласовать эталоны/протокол) | meeting WER ≈−0.18 при нулевом RTF | Почти 0 | **Делать первым** |
| **B** | Расширенный словарь замен (Salute Jazz→СалютДжаз, фаспорта→faster-whisper, …) | meeting ≈−0.16; hard ≈−0.12 | ~0 RTF | **Вторым**; hillclimb |
| **C** | Короткий glossary в `initial_prompt` (без длинного списка) | hard −0.22; meeting −0.10; **smoke регресс** | RTF≈; риск golden | Только с `--analyze` + rollback |
| **D** | beam=1 на medium | WER≈0; RTF meeting −30% | Ниже latency | Включить в fast/balanced decode grid |
| **E** | GigaAM как optional fast-RU engine | RTF ≪ Whisper; smoke ок | EN-жаргон плох; отдельный wheel | Параллельный профиль, не замена |
| **F** | Калибровка VAD/empty_hyp для T3 | potential unblocking fast_speech | Риск мусора | После A–C; live+offline |
| **G** | Turbo / larger Whisper | На текущих фикстурах **не лучше** medium | +RAM ~5 ГБ | Отложить до реальных meeting WAV |
| **H** | Ollama post-edit | Возможен polish терминов | RAM+latency+риск | Opt-in после A–C |
| **I** | Лучший TTS (piper) для T2/T3 | Снижает TTS-артефакт в eval | Dev-only | Для честности T2/T3, не продукт |

## 3. Ранжированный план экспериментов (eval loop)

Один рычаг за прогон; primary = WER на golden (`smoke_ru`+`meeting_ru`); secondary = hard/fast; stop-loss = регресс golden или RTF/RSS сверх бюджета 3700X (ориентир: RTF_pool < 0.7 при N≈4, RSS < ~6 ГБ с запасом ОС).

| Шаг | Рычаг | Команда / проверка | Promote, если |
|-----|-------|--------------------|---------------|
| 0 | Зафиксировать опору | `evals loop --max-tier 3 --no-perfect-hyp --asr faster_whisper --asr-model medium --asr-profile balanced --analyze` | Запись в `evals/history` + baseline snapshot |
| 1 | Number/date normalize | Unit + offline score dual-norm; не менять decode | meeting↓ без smoke↑ |
| 2 | Glossary replacements (expanded) | `evals hillclimb --lever glossary_hotwords --max-tier 2` + расширенная карта | noisy/hard↓, golden без регресса |
| 3 | Short initial_prompt glossary (5–8 терминов) | loop с `--asr-glossary` ×N; сравнить с шагом 0 | hard↓; smoke WER не хуже +0.05 |
| 4 | beam_size 1 vs 3 | decode hillclimb | RTF↓ при WER≈ |
| 5 | T3 empty_hyp: `no_speech` / min_chunk / postprocess floor | max-tier 3; смотреть nonempty rate | fast_speech WER<1 и нет роста галлюцинаций на silence |
| 6 | GigaAM onnx optional profile | local deep; сравнить RTF/WER | smoke/meeting конкурентоспособны → документ профиля `fast_ru` |
| 7 | Реальные meeting WAV (заказчик) | заменить/дополнить synthetic | Пересмотр turbo vs medium |
| 8 | (opt) Ollama correction | отдельный флаг, не default | Jev/human spot-check без выдуманных поручений |

Черновики PR из hillclimb — без auto-merge (как в [`autonomous-eval-loop-ru.md`](autonomous-eval-loop-ru.md) §5).

## 4. Таблица измеренных результатов (сводка)

| Candidate | Artifact | smoke | meeting | hard | fast | RSS MB |
|-----------|----------|------:|--------:|-----:|-----:|-------:|
| fw-medium-balanced | [json](../verification/asr-quality-candidates-2026-12-05/fw-medium-balanced.json) | 0.091 | 0.452 | 0.920 | 1.000 | 3920 |
| fw-small-fast | [json](../verification/asr-quality-candidates-2026-12-05/fw-small-fast.json) | 0.061 | 0.516 | 0.940 | 1.000 | 3920† |
| fw-turbo-balanced | [json](../verification/asr-quality-candidates-2026-12-05/fw-turbo-balanced.json) | 0.182 | 0.548 | 1.000 | 1.000 | 5167 |
| fw-medium-glossary-prompt | [json](../verification/asr-quality-candidates-2026-12-05/fw-medium-glossary-prompt.json) | 0.394 | 0.355 | 0.700 | 1.000 | 6511† |
| fw-medium-beam1 | [json](../verification/asr-quality-candidates-2026-12-05/fw-medium-beam1.json) | 0.091 | 0.452 | 0.920 | 1.000 | 3334 |
| fw-medium-novad | [json](../verification/asr-quality-candidates-2026-12-05/fw-medium-novad.json) | 0.303 | 0.597 | 0.840 | 1.000 | 3945 |
| fw-medium-loose-nsp | [json](../verification/asr-quality-candidates-2026-12-05/fw-medium-loose-nsp.json) | 0.091 | 0.548 | 0.940 | 1.000 | 3951 |
| fw-medium-cond-prev | [json](../verification/asr-quality-candidates-2026-12-05/fw-medium-cond-prev.json) | 0.091 | 0.468 | 0.920 | 1.000 | 3994 |
| post-numbers-on-medium | [json](../verification/asr-quality-candidates-2026-12-05/post-numbers-on-medium.json) | 0.061 | 0.275 | — | 0.966 | — |
| post-glossary-expanded-on-medium | [json](../verification/asr-quality-candidates-2026-12-05/post-glossary-expanded-on-medium.json) | 0.091 | 0.290 | 0.800 | 1.000 | — |
| gigaam-onnx-rnnt | [json](../verification/asr-quality-candidates-2026-12-05/gigaam-onnx-rnnt.json) | 0.061 | 0.500 | 1.000 | 1.000 | 3994‡ |
| v0.1.17 baseline medium | [balanced-t0-t2-0.1.17.json](../../evals/baselines/balanced-t0-t2-0.1.17.json) | 0.182 | 0.484 | 0.940 | — | ~3293 |

†‡ RSS после серии загрузок в одном процессе — ориентир, не cold-start.

## 5. Выводы для заказчика (кратко)

1. На текущих packaged WAV **medium** устойчивее **turbo**; turbo жрёт ~5 ГБ и на жаргоне/датах не выигрывает.
2. Большой кусок meeting WER — **не «глухота» модели**, а расхождение слово↔цифра и написание брендов; это чинится нормализацией и словарём замен почти бесплатно по CPU.
3. T2/T3 сейчас в основном про **synthetic TTS + EN code-switch**; для продуктовых обещаний нужен маленький набор реальных встреч. Подключён external T5: SOVA RuDevices subset (`evals fetch-corpus sova`) — см. [`sova-rudevices-baseline-ru.md`](../verification/sova-rudevices-baseline-ru.md) (medium WER≈0.33; GigaAM v2_rnnt WER≈0.09).
4. **GigaAM** — сильный кандидат на скорость (RTF ~0.03 на 4 vCPU), но не спасает IT-жаргон на espeak.
5. Live-склейка чанков — отдельный класс ошибок; offline loop его не закрывает.
6. Диаризация не в приоритете; Ollama — только opt-in после детерминированных рычагов A–C.

## 6. Не делаем в этом документе

- Изменения дефолтов продукта / merge профилей.
- Автоmerge hillclimb.
- Облачный ASR как default.
