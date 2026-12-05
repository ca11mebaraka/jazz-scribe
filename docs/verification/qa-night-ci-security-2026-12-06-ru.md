# Ночной QA: CI, безопасность, зависимости (2026-12-06)

Репозиторий: `ca11mebaraka/jazz-scribe` @ `main` (база v0.1.21, версию не поднимали).  
Воркер: CI hygiene / security / deps. Локально: **357 pytest**, ruff, bridge npm test, `scan-secrets --fail` — green.

## 1. CI / workflows

| Тема | Было | Сделано |
|------|------|---------|
| Permissions | Только у nightly/release | `contents: read` на CI + selftest-live; release остаётся `contents: write` |
| Pinned actions | `@v4` floating tags | SHA pin + комментарий версии (`checkout@11bd719…` и др.) |
| Кэш | Только `.cache/portable` | + pip (`setup-python` cache + pip wheel cache), npm (`setup-node` + lock), eval history cache |
| Параллельность | lint ∥ test уже | `concurrency` cancel-in-progress на CI/selftest; nightly без cancel |
| Package + CPU torch | CI ставил полный GigaAM/torch | CI: `-SkipGigaAM` (Whisper-only smoke); **release** по-прежнему полный стек + проверка `gigaam` |
| Nightly evals | 0 runs ещё (первый cron 03:17 UTC после создания) | Cache `evals/history/runs.jsonl`, `::error` при regressions, retention артефактов 30д |
| Release SHA256 | Нет checksum asset | Пишет `*.zip.sha256` + `SHA256SUMS`, кладёт в Release |
| Секреты в CI | — | Шаг `scripts/scan-secrets.py --fail` в lint; audit pip/npm **warning-only** |

## 2. Безопасность

- **Секреты в дереве/истории:** `scripts/scan-secrets.py` (gitleaks-like). Working tree + `--history` (50 commits) — clean. Allowlist: `tests/`, `bridge/test/`.
- **Логи без токенов:** `redact_secret_text` в dual-join (`?psw=`, `Bearer`, `JAZZ_SDK_KEY` / `TYPESAFE_API_KEY` / `JAZZ_ROOM_PASSWORD`). Jev client по-прежнему не включает ключ в сообщения об ошибках.
- **Zip-slip:** `Expand-SafeArchive` в `scripts/update-jazz-scribe.ps1` (отклоняет `..`, абсолютные пути, выход за Destination).
- **SHA256 релизов:** updater уже читал digest/checksum assets; release теперь **публикует** `.sha256` / `SHA256SUMS`.
- **Аудиты:** `pip-audit` + `npm audit` в CI (continue-on-error → annotation). Bridge `npm audit`: 0 vuln на момент прогона.
- **Лицензии:** [`docs/licenses-ru.md`](../licenses-ru.md) — MIT продукт, GigaAM/HF, SOVA **CC BY 4.0**, Chromium, Node/Python.
- **SBOM:** [`packaging/sbom.json`](../../packaging/sbom.json) (CycloneDX-like, `scripts/generate-sbom.py`).

## 3. Portable / GigaAM размер

Что урезаем без потери runtime (после install, до zip):

- `__pycache__`, `tests/` внутри site-packages  
- Node `include/` / `share/` / README/CHANGELOG  
- docs/maps/`.d.ts`/LICENSE в `bridge/node_modules` после prune  
- случайные CUDA DLL в `torch/lib`, если CUDA-колесо просочилось  

Веса моделей **по-прежнему не в zip**. CI smoke без GigaAM/torch сильно ускоряет Package job; полный zip — только Release.

Скачивание: retries + Range resume в `models_fetch`; Whisper `snapshot_download` — до 5 попыток с backoff и RU-сообщением про сеть/HF_TOKEN.

## 4. Воспроизводимость

- `requirements/ci.txt` — pinned `pytest==9.2.0`, `ruff==0.17.6`  
- `bridge/package-lock.json` уже был  
- `scripts/verify-clean-install.sh` — чистый venv → ci.txt → `-e .[dev]` → ruff/pytest/scan  
- Локальный freeze: `requirements/dev-freeze.local.txt` (gitignored)

## 5. Что не трогали

ASR-параметры, протокол/bridge-логика, глоссарии, версия/теги. Поведение **release** zip (Whisper+GigaAM/CPU torch) сохранено; изменён только CI smoke (`-SkipGigaAM`).

## 6. Проверки перед push в main

```bat
python -m pip install -r requirements\ci.txt
python -m pip install -e ".[dev]"
python -m ruff check src tests
python -m pytest -q
cd bridge && npm ci && npm test
python scripts\scan-secrets.py --fail
```

Затем: `git pull --rebase origin main` → push в `main` (PR нельзя, 403) → дождаться зелёного CI.

## 7. CI follow-up

1. Push `586ba2e` / run [47566532383](https://github.com/ca11mebaraka/jazz-scribe/actions/runs/47566532383): Lint/Test green; Package failed — portable `self-check` требовал GigaAM.
2. `2c59795`: `-SkipGigaAM` → `JAZZ_SCRIBE_ALLOW_MISSING_GIGAAM=1` (warning, не FAIL). Release без флага.
3. Следующий CI: Test red из-за `test_cli_help_regression` (cp1252 vs `→`/`≤` в help вне `jazz-scribe.cmd`). Фикс: ASCII в help + `_ensure_utf8_stdio()` + UTF-8 env в тестах.

## 8. Итог CI

- Локально: pytest / ruff / bridge / `scan-secrets --fail` green (на момент сдачи ~510+ тестов с hypothesis extras от соседних воркеров).
- Package smoke с `-SkipGigaAM`: зелёный на CI после фиксов — run [47568188638](https://github.com/ca11mebaraka/jazz-scribe/actions/runs/47568188638) (`946eb07`, Lint + Test py3.11/3.12 + Package success ~1.5 мин package).
- Также green: [47568563273](https://github.com/ca11mebaraka/jazz-scribe/actions/runs/47568563273) (`9bf7f36`).
- Собственные коммиты (`e4eafe1`…`6a0a41e`) — предки текущего `main`; артефакты на tip сохранены.
