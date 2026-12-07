# Утренний чеклист заказчика (после ночи 2026-12-06)

Короткие ручные шаги. Агент **не может** закрывать issues (GitHub App 403 на PATCH) и запускать Release `workflow_dispatch` (403).

## 1. Закрыть issues в GitHub UI

Код уже в `main`; закрыть вручную со ссылкой на коммит/отчёт:

- [#52](https://github.com/ca11mebaraka/jazz-scribe/issues/52) — `peak_rss_mb` / latency в `run_meta` (wave 11)
- Probe/housekeeping (если ещё open): [#1](https://github.com/ca11mebaraka/jazz-scribe/issues/1), [#42](https://github.com/ca11mebaraka/jazz-scribe/issues/42), [#43](https://github.com/ca11mebaraka/jazz-scribe/issues/43), [#115](https://github.com/ca11mebaraka/jazz-scribe/issues/115), [#116](https://github.com/ca11mebaraka/jazz-scribe/issues/116)
- Epic research [#3](https://github.com/ca11mebaraka/jazz-scribe/issues/3) — чеклист выполнен (см. `docs/backlog.md`)

## 2. Release dry-run 0.1.23 candidate

Пакет на tip: **0.1.23**. GitHub → Actions → **Release** → Run workflow, ветка **main**:

- `dry_run=true`
- `candidate_label=0.1.23-candidate`
- `compare_builds=false`, если не нужна вторая полная сборка

Локально до клика:

```bash
python scripts/release_checklist.py --skip-network
```

Репетиция: [`docs/verification/qa-release-rehearsal-0.1.22-ru.md`](verification/qa-release-rehearsal-0.1.22-ru.md).  
Заметки кандидата: [`docs/release-notes/v0.1.23-ru.md`](release-notes/v0.1.23-ru.md).  
Статический разбор workflow/updater: [`docs/verification/qa-release-workflow-static-2026-12-06-ru.md`](verification/qa-release-workflow-static-2026-12-06-ru.md).  
Аудит зависимостей: [`docs/verification/qa-deps-audit-2026-12-06-ru.md`](verification/qa-deps-audit-2026-12-06-ru.md).

## 3. Проверить Ollama (protocol LLM)

На машине с Ollama (не cloud-agent). Честный probe сейчас — **probe-v6** (`n6*`);
v4/v5 burned. Defaults: `provider=none`; при локальном LLM рекомендовать `hybrid_v2`
(ADR 0014). Cloud never default.

Baseline extractive:

```bash
PYTHONPATH=src python scripts/eval_probe_before_after.py --prefix n6 --label morning-rules
# tip after commitment/EN fixes: ~action_f1 1.0 / deadline_acc ~0.95 on sealed v6
# also record burned v5: --prefix n5 (expect ~0.90 / ~0.67)
```

LLM/hybrid (opt-in local):

```bash
ollama serve
ollama pull qwen2.5:3b-instruct-q4_K_M   # предпочтительно; 1.5b минимум; 7B при ≥10 GiB
python scripts/eval_protocol_llm.py --provider none --split probe
python scripts/eval_protocol_llm.py --provider hybrid_v2 \
  --base-url http://127.0.0.1:11434 \
  --model qwen2.5:3b-instruct-q4_K_M --split probe \
  --out docs/verification/protocol-llm-morning-eval.json
# optional: --provider openai_compatible for full-LLM comparison (not default)
```

Измеренное (llama.cpp CPU, 2026-12-06): extractive v6 **1.0/0.95**; hybrid_v2+3B
**0.76/0.35**; hybrid_v2+7B **0.81/0.40** — LLM не бьёт rules на sealed v6.
См. [`verification/protocol-llm-3b-probe-v6-2026-12-06.md`](verification/protocol-llm-3b-probe-v6-2026-12-06.md).

Подробнее: [`docs/runbook/llm-local.md`](runbook/llm-local.md); ADR [`0014`](adr/0014-protocol-honest-baseline-and-defaults.md);
probe-v6: [`verification/protocol-probe-v6-oneshot-2026-12-06.md`](verification/protocol-probe-v6-oneshot-2026-12-06.md).

## 4. Windows-прогон кандидата 0.1.23

После dry-run artifact / или текущий `v0.1.21` zip + tip `main`:

```powershell
# из распакованного portable
.\jazz-scribe.cmd doctor
.\jazz-scribe.cmd --help
.\jazz-scribe.cmd --version
.\jazz-scribe.cmd selftest --mode offline --perfect-hyp --asr mock
# полевой latency (#55): см. docs/verification/windows-asr-latency-procedure-ru.md
```

Updater smoke:

```powershell
pwsh -File scripts/update-jazz-scribe.ps1 -InstallDir <extract> -Force -DryRun
```

### 4a. Апгрейд каталога 0.1.21 + путь с кириллицей (опционально)

Автотесты: [`docs/verification/qa-upgrade-paths-negatives-2026-12-06-ru.md`](verification/qa-upgrade-paths-negatives-2026-12-06-ru.md).

На Windows вручную:

1. Открыть существующую папку встречи от **v0.1.21** (или 0.1.19) актуальным `main` / portable: `protocol --meeting-id …`, убедиться что `transcript.*` / `run_meta.json` на месте.
2. Прогнать doctor/preflight/selftest из каталога с пробелами и кириллицей, например `%USERPROFILE%\Документы Jazz\portable`.
3. Негатив: битый `config\jazz-scribe.toml` не должен ронять CLI (settings fallback); при полном диске — сообщение `disk_low` / `disk_full` на русском.

## 5. Сверить CI tip

Проверить **по SHA последнего пуша на main**, не по имени ветки: Lint + Test 3.11/3.12/3.13 + pwsh — success. Цель wall основного CI &lt; 10 мин (эталон ~4.5–5 мин).

## 6. Отчёты ночи (чтение)

| Область | Отчёт |
|---------|-------|
| Core/CLI | [`docs/verification/qa-night-core-cli-2026-12-06-ru.md`](verification/qa-night-core-cli-2026-12-06-ru.md) |
| Регрессия vs 0.1.21 | [`docs/verification/qa-regression-vs-0.1.21-2026-12-06-ru.md`](verification/qa-regression-vs-0.1.21-2026-12-06-ru.md) |
| Апгрейд/unicode/негативы | [`docs/verification/qa-upgrade-paths-negatives-2026-12-06-ru.md`](verification/qa-upgrade-paths-negatives-2026-12-06-ru.md) |
| Protocol | [`docs/verification/qa-night-protocol-2026-12-06-ru.md`](verification/qa-night-protocol-2026-12-06-ru.md) |
| Live/bridge | [`docs/verification/qa-night-live-2026-12-06-ru.md`](verification/qa-night-live-2026-12-06-ru.md) |
| CI duty | [`docs/verification/qa-ci-duty-2026-12-06-ru.md`](verification/qa-ci-duty-2026-12-06-ru.md) |
| Deps audit | [`docs/verification/qa-deps-audit-2026-12-06-ru.md`](verification/qa-deps-audit-2026-12-06-ru.md) |
| Release notes 0.1.23 | [`docs/release-notes/v0.1.23-ru.md`](release-notes/v0.1.23-ru.md) |
| Board | [`docs/backlog.md`](backlog.md) · процесс [`docs/tracker-process-ru.md`](tracker-process-ru.md) |
