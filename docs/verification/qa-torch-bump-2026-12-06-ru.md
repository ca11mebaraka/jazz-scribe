# Torch bump candidate — 2026-12-06 (Europe/Moscow)

Цель: найти **ближайший** pin `torch`/`torchaudio` без known advisories (pip-audit), совместимый с GigaAM/portable Windows; прогнать регресс; **не вливать в main** без решения заказчика.

Ветка с пинами (только подготовка): [`cursor/torch-bump-2.13-ca2f`](https://github.com/ca11mebaraka/jazz-scribe/tree/cursor/torch-bump-2.13-ca2f) · SHA `1800e0c`.

## Рекомендация

| Вопрос | Ответ |
|--------|--------|
| Обновлять сейчас в main / 0.1.22? | **Нет** — ждать решения заказчика |
| Кандидат pin | **`torch==2.13.0` + `torchaudio==2.11.0`** (CPU index `download.pytorch.org/whl/cpu`) |
| Почему не «просто 2.6.0»? | 2.6.0 закрывает CVE-2025-32434, но pip-audit всё ещё находит десятки GHSA/PYSEC; **2.13.0 — ближайший torch без known vulns** |
| torchaudio | На CPU-index нет 2.13.x; **2.11.0** — последний win/linux CPU wheel; пара `2.13.0+2.11.0` audit-clean |
| GigaAM | **PyPI `gigaam==0.1.0` требует `torch/torchaudio ≤2.5.1`** — блокирует честный bump. Upstream GitHub **GigaAM 1.0.0** уже `torch` optional `≥2.6`. Ветка ставит gigaam из git до появления PyPI ≥1.0 |
| Качество ASR | SOVA n=160 сторож **пройден** (WER ≈ pin 0.052) |
| Размер zip | Ожидаемо **меньше** (~−80 МиБ только на CPU torch win wheel) |
| На что смотреть перед merge | Windows Release dry-run zip; import `gigaam`/`torch` в portable; SOVA watch на Win runner; API gigaam 1.0 vs product `v2_rnnt`; pin gigaam на PyPI когда выйдет; onnx/onnxruntime bump вместе с 1.0.0 |

## Advisories (pip-audit)

Команда: `python -m pip_audit -r requirements/portable-asr.txt` (и пробные pin-файлы).

| Pin | Known vulns (torch) | Комментарий |
|-----|---------------------|-------------|
| 2.5.1 (main сегодня) | **19** | в т.ч. PYSEC-2025-41 / CVE-2025-32434 (`torch.load` RCE), фикс с 2.6.0; ряд других → 2.7.1…2.13.0 |
| 2.6.0 | много | минимальный фикс critical RCE, не «clean» |
| 2.7.1 / 2.8 / 2.9.1 / 2.10 | убывает | остаётся GHSA-rrmf-rvhw-rf47 до 2.13.0 |
| **2.13.0** (+ torchaudio 2.11.0) | **0** | выбранный кандидат |

## Совместимость GigaAM

| Источник | Версия | Torch constraint |
|----------|--------|------------------|
| PyPI | 0.1.0 | `torch <=2.5.1`, `torchaudio <=2.5.1` |
| GitHub `salute-developers/GigaAM` main | 1.0.0 | core без torch; optional `[torch]`: `torch>=2.6`, `torchaudio>=2.6` |

На ветке packaging: CPU torch/torchaudio → `pip install "gigaam @ git+https://github.com/salute-developers/GigaAM.git"` → `jazz-scribe[asr-gigaam] --no-deps`.

`load_model` / `transcribe` для product model **`v2_rnnt`** сохраняются в 1.0.0 (проверено импортом + SOVA).

## Прогоны на ветке (Linux agent, CPU)

Окружение: Python 3.12 venv, `torch 2.13.0+cpu`, `torchaudio 2.11.0+cpu`, `gigaam 1.0.0` (git).

| Проверка | Результат |
|----------|-----------|
| `pytest tests` | **996 passed**, 1 skipped (~104 с) |
| SOVA `selftest --mode offline --corpus sova_rudevices --asr gigaam` | **pass=True** |
| WER | **0.05295** |
| `check_sova_wer_watch.py` vs pin **0.052** | **ok** (Δ **+0.0009**; max_wer 0.07 / max_delta 0.015) |
| CER | 0.02357 (pin CER 0.024) |
| RTF | **0.0728** (audio 581 s / asr 42.3 s) |
| Peak RSS | ~1587 МиБ |

### Размер portable zip (оценка, без Windows UI build)

Референс репетиции 0.1.22: zip ~**421 МиБ** (`qa-release-rehearsal-0.1.22-ru.md`).

CPU win `cp312` wheels (Content-Length с `download.pytorch.org/whl/cpu`):

| Артефакт | 2.5.1 / 2.5.1 | кандидат 2.13.0 / 2.11.0 | Δ |
|----------|---------------|---------------------------|---|
| torch | 205 405 035 B (~196 МиБ) | 121 933 498 B (~116 МиБ) | **≈ −80 МиБ** |
| torchaudio | 2 419 912 B (~2.3 МиБ) | 326 400 B (~0.3 МиБ) | **≈ −2 МиБ** |

Ожидаемый zip ≈ **~340 МиБ** до учёта смены onnx/onnxruntime из GigaAM 1.0 — всё ещё ≪ soft 1.5 GiB / hard 2 GiB. Полный Windows `package-windows.ps1` + Release dry-run **не гонялись** на этом Linux agent (нужен UI/runner заказчика).

## Риски / на что смотреть

1. **Зависимость от git GigaAM** до PyPI 1.0.0 — воспроизводимость/SBOM; после релиза PyPI закрепить версию.
2. **API/веса 1.0.0** — SOVA `v2_rnnt` ок здесь; проверить Win portable import + первый download CDN.
3. **onnx 1.19 / onnxruntime 1.23** тянутся с GigaAM 1.0 — отдельный размер/совместимость Win embed Python.
4. **Не смешивать** с CUDA PyPI wheels — только CPU index.
5. Минимальный security-only путь (если git GigaAM неприемлем): остаться на 2.5.1 **или** ждать PyPI gigaam; форс `--no-deps` на 0.1.0 + torch>2.5.1 **не тестировался** и не рекомендуется.

## Решение заказчика (чеклист)

- [ ] Разрешить merge `cursor/torch-bump-2.13-ca2f` в main?
- [ ] Допустима установка GigaAM с GitHub до PyPI 1.0.0?
- [ ] Нужен Windows Release `dry_run=true` до merge?
- [ ] Обновлять SBOM / `docs/licenses-ru.md` / runbook pin notes при merge?

## Команды повтора

```bash
git checkout cursor/torch-bump-2.13-ca2f
python -m pip_audit -r requirements/portable-asr.txt
python -m venv .venv && .venv/bin/pip install -e ".[dev]" -r requirements/ci.txt
.venv/bin/pip install torch==2.13.0 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install "gigaam @ git+https://github.com/salute-developers/GigaAM.git"
.venv/bin/python -m pytest tests -q
.venv/bin/python -m jazz_scribe evals fetch-corpus sova --n 160
.venv/bin/python -m jazz_scribe selftest --mode offline --corpus sova_rudevices --asr gigaam --out-dir /tmp/sova-torch-bump
.venv/bin/python scripts/check_sova_wer_watch.py --report /tmp/sova-torch-bump/selftest-report.json
```
