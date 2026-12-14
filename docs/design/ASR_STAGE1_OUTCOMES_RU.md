# Stage 1 — итоги Technical Spike (#251)

**Роль:** архитектура / docs (часть 2).  
**Дата:** 2026-12-14 (Europe/Moscow).  
**Измерения:** PR [#253](https://github.com/ca11mebaraka/jazz-scribe/pull/253) (`cursor/asr-stage1-spike-0f78`), raw `docs/research/asr-stage1-spike-raw.json` (`schema` `jazz-scribe.asr-stage1-spike.v1`, `generated_at` 2026-12-14T06:03:08Z); сводка `docs/research/asr-stage1-spike-ru.md`; store handoff `internal/task251-spike/HANDOFF-architect.md`.  
**Разбор гейта (часть 1):** [`ASR_STAGE1_DWER_GATE_ANALYSIS_RU.md`](ASR_STAGE1_DWER_GATE_ANALYSIS_RU.md).  
**Цифры:** только из raw/handoff. Нет данных → **NOT RUN** / **SKIPPED**.  
**Product default:** GigaAM **v2** — **не менять**.

---

## 1. Вердикт по гейту ΔWER ≤ 0,5 п.п.

| Пара (intra4) | ΔWER п.п. | Статус | Класс |
|---------------|----------:|--------|-------|
| community INT8 − official FP32 | **+6,945** | **FAIL** | **[измерение]** #253 |
| community INT8 − community FP32 | **+6,945** | **FAIL** | **[измерение]** (WER FP32 совпал 0,459265) |
| experimental ORT dynamic INT8 (official encoder) − official FP32 | **+2,414** | **FAIL** | **[измерение]** UNTRUSTED |

**Итог гейта A:** **FAIL** на всех доступных INT8 путях. Experimental ORT лучше community (~2,4 vs ~6,9 п.п.), но порог **не** берёт. Официального Sber INT8 **нет** (`official_int8_recipe.status=SKIPPED`) — закрыть гейт «trusted INT8» пока **невозможно**.

**Product / migration:** **NO-GO** смены default на v4/INT8. ADR-0007 остаётся.

---

## 2. Статусы Stage 1 (Done-when)

| Пункт | Статус | Evidence |
|-------|--------|----------|
| Official `to_onnx` FP32 `v4_rnnt` | **OK** | encoder ~953 MB + advance; SHA256 в raw |
| Official INT8 / QDQ recipe | **SKIPPED** | нет в salute-developers/GigaAM tip |
| Experimental ORT `quantize_dynamic` QUInt8 | **OK (UNTRUSTED)** | ~240 MB encoder; research only |
| ΔWER gate ≤0,5 п.п. | **FAIL** | §1 |
| Isolated cold RSS / start (Linux) | **измерено** | prod ~1937 MiB FAIL ≤1,5 ГБ; community INT8 ~495 PASS; experimental ~913 PASS; official FP32 ~1892 FAIL |
| Silero crosstalk (synth) | **OK** | 8 кейсов; `mean_ref_missing_vad_only=0`; lexical proxy |
| Windows 16 GB owner NFR | **NOT RUN** | launcher в #253; цифр нет |
| Distro size / 8 h soak | **NOT RUN** | — |

**Stage 1 spike (измерения Linux):** **завершён** с результатом **гейт WER FAIL + official INT8 SKIPPED**.  
**Stage 1 «зелёный гейт»:** **не достигнут**.

---

## 3. Связь с гипотезами части 1

| Гипотеза | После #253 |
|----------|------------|
| H1 чужой community INT8 | **Поддержана**: experimental на official encoder дал меньший ΔWER (+2,4 vs +6,9), т.е. community quantize хуже; но гейт всё равно FAIL |
| H2 калибровка | **открыта**: official INT8 recipe отсутствует; dynamic ORT без калибровочного корпуса Sber |
| H3 набор нод | **частично**: quantize только encoder (advance FP32) — лучше community full INT8, недостаточно |
| H4 official vs community FP32 | Community FP32 WER **==** official FP32 на корпусе → Δ community INT8 не из «плохого FP32 baseline» |
| H5 scoring | Не опровергнута как главный драйвер; одинаковый scorer |
| H6 threads | Не перепроверялась отдельно; гейт на intra4 |

---

## 4. Что дальше (не в этом PR)

1. Без **официального** INT8/калибровки — не планировать Stage 2 default flip.  
2. Owner Windows прогон: `scripts/run-asr-stage1-spike.ps1` (#253) → заполнить NFR Win.  
3. Опционально: PTQ/калибровка на синтетике selftest (отдельный spike), если владелец даст GO на research.  
4. Silero ONNX: crosstalk на synth OK — не блокер Stage 1; lexical cuts на реальных встречах по-прежнему **не** измерялись (privacy).

---

## 5. 403 — комментарий #251 (итог docs)

> ARCH Stage 1 part 2: итоги в `docs/design/ASR_STAGE1_OUTCOMES_RU.md`. Гейт ΔWER: community **FAIL +6,945 п.п.**; experimental ORT INT8 **FAIL +2,414 п.п.**; official INT8 **SKIPPED**. Silero synth crosstalk OK (8). Default v2 unchanged. Refs #251; measurements PR #253.
