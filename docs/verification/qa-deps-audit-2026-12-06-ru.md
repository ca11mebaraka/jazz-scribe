# Аудит зависимостей — 2026-12-06 (Europe/Moscow)

Кандидат релиза **0.1.22** (пакет ещё **0.1.21**). Инструменты: `pip-audit` 2.9.0, `npm audit`, сверка пинов + `docs/licenses-ru.md` + `packaging/sbom.json`.

## Итог

| Область | Результат |
|---------|-----------|
| `requirements/ci.txt` (pip-audit) | **0 известных CVE** |
| `bridge` runtime (`npm audit --omit=dev`) | **0 vulnerabilities** |
| `requirements/portable-asr.txt` (torch 2.5.1) | **известные advisories** — см. ниже; bump torch вне scope ночи (ломает pin + размер zip) |
| Пины CI / portable | на месте (`ci.txt`, `portable-asr.txt`, `bridge/package-lock.json`) |
| Лицензии | сводка актуальна: [`docs/licenses-ru.md`](../licenses-ru.md); SBOM пересобран `scripts/generate-sbom.py` |

## Пины (закреплено)

### CI / dev (`requirements/ci.txt`)

| Пакет | Версия |
|-------|--------|
| pytest | 9.2.0 |
| ruff | 0.17.6 |
| hypothesis | 6.170.29 |
| pytest-cov | 7.1.0 |
| coverage | 7.18.0 |
| pytest-randomly | 3.16.0 |
| pytest-xdist | 3.8.0 |
| mypy | 1.19.1 |
| tzdata | 2025.2 |

### Portable ASR (`requirements/portable-asr.txt`)

| Пакет | Версия | Примечание |
|-------|--------|-----------|
| torch | 2.5.1 | CPU wheel (`download.pytorch.org/whl/cpu`) |
| torchaudio | 2.5.1 | вместе с torch |

`faster-whisper` / `gigaam` тянутся extras из `pyproject.toml` при `package-windows.ps1` (полный релиз без `-SkipGigaAM`).

### Bridge npm (runtime)

| Пакет | Версия (lock / resolved) |
|-------|--------------------------|
| `@salutejs/jazz-sdk-web` | 26.11.23 |
| `@salutejs/jazz-sdk-web-plugins` | 26.11.23 |
| `playwright-core` | 1.65.2 |
| `rxjs` | 7.8.2 |
| `immer` | 11.2.14 |
| `ditox` / `nrgy` / `rx-effects` / `events` | lock |

## pip-audit

```bash
python -m pip_audit -r requirements/ci.txt
python -m pip_audit -r requirements/portable-asr.txt
```

- **ci.txt:** `No known vulnerabilities found`.
- **portable-asr.txt:** advisories на **torch 2.5.1** (семейство PYSEC/GHSA; рекомендованные фиксы часто ≥2.6–2.10). Для portable Windows сейчас сознательно pin 2.5.1 (CPU + GigaAM). **Рекомендация на утро:** отдельный тикет на bump torch/torchaudio с регрессией Package/Release и размером zip — не менять в рамках дежурства.

## npm audit

```bash
cd bridge && npm audit --omit=dev
```

`found 0 vulnerabilities`.

## Лицензии / SBOM

- Человекочитаемо: [`docs/licenses-ru.md`](../licenses-ru.md) (MIT продукт, PSF CPython, MIT Node, BSD-style torch, GigaAM — проверить карточку модели, SOVA CC BY 4.0 opt-in).
- Машинно: `python scripts/generate-sbom.py` → `packaging/sbom.json` (~178 компонентов на момент прогона).

## Команды повтора

```bash
python scripts/release_checklist.py --candidate 0.1.22 --skip-network
python -m pip_audit -r requirements/ci.txt
python -m pip_audit -r requirements/portable-asr.txt
cd bridge && npm audit --omit=dev
python scripts/generate-sbom.py
```
