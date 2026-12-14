# Stage 1 — разбор провала гейта ΔWER INT8−FP32 (#251)

**Роль:** архитектура / docs (задача владельца Issue [#251](https://github.com/ca11mebaraka/jazz-scribe/issues/251)).  
**Дата:** 2026-12-14 (Europe/Moscow).  
**База:** `main` @ `e0fdb8d` (после #249).  
**Измерения (часть 1):** task47 / [#248](https://github.com/ca11mebaraka/jazz-scribe/pull/248) — [`../research/task47-asr-migration-raw.json`](../research/task47-asr-migration-raw.json).  
**Измерения (часть 2):** [#253](https://github.com/ca11mebaraka/jazz-scribe/pull/253) — `docs/research/asr-stage1-spike-raw.json`; итоги [`ASR_STAGE1_OUTCOMES_RU.md`](ASR_STAGE1_OUTCOMES_RU.md).  
**Product default:** GigaAM **v2** (ADR-0007) — **не менять**.

Связанные: [`ASR_STAGE1_OUTCOMES_RU.md`](ASR_STAGE1_OUTCOMES_RU.md), [`ASR_BENCHMARK_PLAN.md`](ASR_BENCHMARK_PLAN.md), [`ASR_MIGRATION_ROADMAP.md`](ASR_MIGRATION_ROADMAP.md), [`ASR_MIGRATION_ASSESSMENT.md`](ASR_MIGRATION_ASSESSMENT.md), [`ASR_RISK_REGISTER.md`](ASR_RISK_REGISTER.md), [ADR-0017](../adr/0017-asr-gigaam-v4-ort-silero-assessment.md).

Легенда: **[измерение]** · **[расчёт]** · **[гипотеза]** · **[ожидается]**.

---

## 1. Факт гейта (уже измерен)

| Поле | Значение | Класс |
|------|----------|-------|
| Гейт NFR | ΔWER **INT8 − FP32** ≤ **0,5 п.п.** (e2e RNNT, без VAD) | план §5 |
| FP32 WER (mean, 24 utt, intra=4) | **0,459265** | **[измерение]** |
| INT8 WER (community, same) | **0,52871** | **[измерение]** |
| ΔWER | **+0,0694 ≈ +6,9 п.п.** | **[расчёт]** |
| Вердикт гейта A | **FAIL** | — |
| Отдельно: INT8 − prod `v2_rnnt` | **~+14,8…14,9 п.п.** | **[расчёт]** (не смешивать с гейтом A) |
| INT8 артефакт | HF `istupakov/gigaam-v4-onnx` `*.int8.onnx` via `onnx_asr` | **[измерение]** provenance |
| Official Sber `to_onnx` + свой INT8 | **SKIPPED** в task47 (PyPI `gigaam==0.1.0` без `v4_*`) | **[измерение]** |
| Калибровка / рецепт quantize community | **не задокументированы** в spike | **SKIPPED** |

**Итог по community INT8 (сейчас):** гейт A **закрыт отрицательно**; ship / product default — **NO-GO**. RAM/RTF community ORT на Linux subprocess — отдельно PASS (см. assessment); они **не** отменяют FAIL по ΔWER.

---

## 2. Гипотезы причины FAIL (+6,9 п.п.)

Ранжирование = **[гипотеза]** (приоритет проверки для Stage 1). Ни одна гипотеза не подтверждена новым прогоном в этом PR.

### H1 — Чужой INT8 / чужой рецепт quantize (приоритет 1)

Community `*.int8.onnx` — **не** выход официального `gigaam.to_onnx()` + контролируемой пост-квантизации Sber.  
Возможны: другой калибровочный корпус, другой op-set / QDQ vs Dynamic, другой набор квантизуемых нод (encoder vs joint), рассинхрон decoder/joint с FP32 graph.  
**Следствие:** ΔWER отражает **качество чужого INT8**, а не «потолок» ORT INT8 после trusted export.  
**Проверка:** official FP32 export → свой INT8 с известным рецептом → тот же scorer/корпус → снова гейт A. Пока нет — **SKIPPED**.

### H2 — Калибровка (приоритет 2)

Если INT8 static/PTQ: калибровка на речи, далёкой от нашего синтетического selftest (шум, темп, термины), даёт систематический сдвиг logits → рост WER. Dynamic quant без калибровки — другой класс ошибки.  
**Проверка:** зафиксировать в отчёте разработчика: static vs dynamic; датасет калибровки (или «unknown community»); повтор с калибровкой на **синтетике** selftest (только fixtures, без реальных встреч). Без данных — **SKIPPED**.

### H3 — Набор квантизуемых нод / precision joint (приоритет 3)

RNNT joint + decoder чувствительны к INT8; community квантует все три файла (`encoder`/`decoder`/`joint` `.int8`).  
**Гипотеза:** mixed precision (FP32 joint / INT8 encoder only) сужает ΔWER.  
**Проверка:** A/B с тем же FP32 baseline: (a) full INT8; (b) encoder-only INT8; (c) FP16 если ORT позволяет на CPU. Нет прогона — **SKIPPED**.

### H4 — Official vs community graph / preprocessing (приоритет 4)

FP32 и INT8 в task47 оба через community hub ORT path; ΔWER **между** ними всё равно FAIL — значит проблема не только «v4 vs v2», а именно **INT8 vs FP32 на этом графе**.  
Отдельно: official `to_onnx` может дать **другой** граф (имена входов, нормализация, length dims) → WER FP32 official может отличаться от community FP32 0,459.  
**Проверка:** сравнить WER **official FP32** vs **community FP32** на тех же 24 utt; затем official INT8 vs official FP32. Official FP32/INT8 сейчас **SKIPPED/ожидается**.

### H5 — Scoring / нормализация / сегментация (низкий приоритет)

Одинаковый `normalize_text` / scorer в матрице task47 для FP32 и INT8; VAD в гейте A **выключен**. Маловероятно как главный драйвер +6,9 п.п., но при смене пайплайна Stage 1 — зафиксировать byte-идентичность pre/post processing.  
**Проверка:** diff hyp-файлов FP32 vs INT8 на 2–3 utt с max ΔWER (качественная выборка, без новых «средних»).

### H6 — ORT / EP / threads (низкий приоритет)

`intra_op` 2/4/8 менял RTF сильнее, чем ожидаемый WER; WER в отчёте task47 для гейта — @intra4.  
**Гипотеза:** EP/оптимизации ORT редко дают +6,9 п.п. сами по себе.  
**Проверка:** один контрольный прогон INT8 @intra2 vs @intra4 на том же артефакте; если ΔWER ≈0 — снять H6. **ожидается**.

---

## 3. План проверки (для разработки Stage 1)

Порядок жёсткий: **не** крутить Windows-матрицу, пока не закрыт provenance INT8.

| # | Шаг | Артефакт / критерий | Статус после #253 |
|---|-----|---------------------|-------------------|
| 1 | Official `gigaam` git/`v4_*` + `to_onnx` FP32; SHA256; без absolute paths в `scripts/` | FP32 ONNX + лог экспорта | **OK** (`official_export.status=OK`) |
| 2 | Собственный INT8 по **задокументированному** рецепту (калибровка / dynamic / какие ноды) | INT8 + recipe | **SKIPPED** official Sber; experimental ORT dynamic QUInt8 encoder-only **UNTRUSTED** |
| 3 | Повтор гейта A: ΔWER INT8−FP32 на 24 synth utt, тот же scorer | PASS ≤0,5 п.п. или FAIL с числом | **FAIL** community **+6,945** п.п.; experimental **+2,414** п.п. |
| 4 | Если FAIL: A/B H3 (encoder-only / mixed) на том же export | таблица WER | **частично**: encoder-only experimental измерен; гейт всё равно FAIL |
| 5 | Isolated cold RSS + cold start C1–C3 (свежий процесс) | ≤1,5 ГБ / ≤5 с или FAIL | **измерено** Linux (см. outcomes); prod/official FP32 RSS FAIL ≤1,5 ГБ |
| 6 | Silero ONNX: lexical cut / crosstalk на synth (+шум); иначе SKIP | метрика или SKIPPED | **OK** 8 synth; `mean_ref_missing_vad_only=0` |
| 7 | Скрипт замера Windows 10/11 x64 16 ГБ (threads 2/4/8) — **запуск у владельца** | script в `scripts/`; Win цифры | script **есть** (#253); цифры **NOT RUN** |

**Запрещено в Stage 1:** менять `PROFILE_MODELS` / ADR-0007 default; выдавать community INT8 за official; подставлять выдуманные WER/RSS.

---

## 4. Вердикт по гейту

### Часть 1 (до #253)

| Вопрос | Ответ |
|--------|--------|
| Гейт A на **community** INT8 | **FAIL** (+6,9 п.п.) — task47 |
| Менять production default на v4/INT8 | **Нет** (NO-GO) |
| Official-export PoC | **Да** — CONDITIONAL GO как исследование (ADR-0017) |

### Часть 2 (после #253) — канон: [`ASR_STAGE1_OUTCOMES_RU.md`](ASR_STAGE1_OUTCOMES_RU.md)

| Вопрос | Ответ |
|--------|--------|
| Official `to_onnx` FP32 | **OK** |
| Official Sber INT8 | **SKIPPED** |
| Гейт A community INT8 − FP32 | **FAIL +6,945 п.п.** |
| Гейт A experimental ORT INT8 − official FP32 | **FAIL +2,414 п.п.** (UNTRUSTED) |
| Stage 1 spike (Linux measurements) | **завершён** с FAIL гейта + SKIPPED official INT8 |
| Stage 1 «зелёный гейт» / migrate default | **не достигнут** / **NO-GO** |
| Product default v2 | **без изменений** |

H1–H4 после #253: см. outcomes §3 (H1 поддержана; H4 — FP32 WER совпал; trusted INT8 всё ещё отсутствует).

---

## 5. Тексты на случай 403 (issue comment)

**#251 (часть 2 — итог):**

> ARCH Stage 1 part 2: итоги в `docs/design/ASR_STAGE1_OUTCOMES_RU.md`. Гейт ΔWER: community **FAIL +6,945 п.п.**; experimental ORT INT8 **FAIL +2,414 п.п.**; official INT8 **SKIPPED**. Silero synth crosstalk OK (8). Default v2 unchanged. Refs #251; measurements PR #253.

**#251 (часть 1 — архив):**

> AUDIT/ARCH note (Stage 1 docs): разбор FAIL гейта ΔWER INT8−FP32 (+6,9 п.п. community) — гипотезы H1–H6 и план проверки в `docs/design/ASR_STAGE1_DWER_GATE_ANALYSIS_RU.md`. Production default v2 не меняется. Refs #251.

**#235 / #236 (синхронизация backlog, уже closed на GitHub):**

> Docs sync: findings #235/#236 отражены в `docs/backlog.md` как **closed** после VERIFIED владельцем/Dot (fix PR #245/#246). Журнал #226 не закрывать.
