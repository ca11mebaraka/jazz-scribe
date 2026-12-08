# Дизайн: полная заморозка зависимостей portable

Дата: 2026-12-08 (Europe/Moscow).  
Статус: **design → implement** (ветка `cursor/portable-full-freeze-769a`, база `main` / v0.1.31).  
Репозиторий: `ca11mebaraka/jazz-scribe`.  
Связь: инциденты O4 на 0.1.31 (hf_xet 1.8.2; `dist-info/requested`; numpy в constraints), `tests/test_portable_runtime_pins.py`, `requirements/portable-constraints.txt`, ADR-0016.

## 1. Проблема

Релиз 0.1.31 пересобирали несколько раз при неизменном коде продукта: гейт O4 («runtime lineage changed») ловил дрейф рантайма.

| Попытка | Симптом | Корень |
|---------|---------|--------|
| 1 | `hf_xet.pyd` 9512960→10208256 | `huggingface_hub` тянет `hf_xet` без верхней границы |
| 2 | `only_in_current=requested`, RECORD 701→788 | явный `pip install hf_xet==…` пишет `dist-info/requested` |
| 3 | `only_in_base=numpy…/requested`, RECORD 100392→100305 | numpy в constraints: явный шаг стал no-op, маркер пропал |

Частичный пин только `hf_xet` недостаточен: любой другой транзитивный пакет с бинарём может повторить (1). Нужна **полная** заморозка набора portable.

Версию пакета, `CHANGELOG.md`, `docs/release-notes/`, `[project.scripts]`, правила `runtime_fingerprint.*` **не трогаем**.

## 2. Варианты полноты проверки

| Вариант | Суть | Плюсы | Минусы |
|---------|------|-------|--------|
| A. `importlib.metadata.distributions()` в CI | Сверка живого env со списком | Ловит фактическую установку | CI Linux env ≠ Windows portable; шум и ложные падения |
| B. Сеть + `pip install` в тесте | Собирать env на каждый PR | Близко к релизу | Долго, flaky, не «метаданные без сети» |
| **C. Эталон freeze ↔ constraints (+ явные пины)** | Статическая сверка файлов в репо | Падает на PR без сети; осознанное обновление эталона | Не исполняет pip; доверие к эталону от релизной сборки |

**Рекомендация: C.** Эталон снимается с релизной portable-сборки (без `-SkipGigaAM`, CPU torch) через `runtime\python\python.exe -m pip freeze`.

## 3. Решение

### 3.1. Артефакт эталона

- Файл `requirements/portable-freeze-0.1.31.txt` — полный `pip freeze` успешной сборки 0.1.31 (fingerprint `sha256:dcf2082b…`).
- Обновление эталона — только осознанно (новый релизный runtime), с сравнением и проверкой O4.

### 3.2. `portable-constraints.txt`

- Все пакеты из freeze с `==`, **кроме** явно устанавливаемых `package-windows.ps1`.
- По факту скрипта явные продуктовые пины: `torch`, `torchaudio`, `numpy` (плюс сам `jazz-scribe` / path-install — не в constraints).
- Bootstrap `pip`/`setuptools`/`wheel` остаётся явным шагом до ASR; `setuptools`/`wheel` из freeze **могут** быть в constraints (REQUESTED уже записан до `-c`).
- Транзитивные (в т.ч. `hf_xet`) — только через `-c`, никогда `pip install pkg==X`.
- `-c` передавать и в установку `[asr-whisper]`, и в `[asr-gigaam]` (иначе хвост GigaAM снова плавает).

### 3.3. Тест на PR

Расширить `tests/test_portable_runtime_pins.py` (без сети):

1. Каждый пин constraints присутствует в эталоне freeze (нормализация имён PEP 503).
2. Каждый пакет freeze покрыт constraints **или** списком явных (`EXPLICITLY_INSTALLED` + path `jazz-scribe`).
3. Сохранить правила: floating через `-c`; numpy/torch/torchaudio не в constraints.
4. Негатив (в отчёте): лишний пакет в constraints → fail; удаление из constraints пакета из эталона → fail.

### 3.4. Документация

`requirements/README.md`: зачем constraints vs `portable-asr.txt`; правило `dist-info/requested`; как обновлять пины (собрать → freeze → сравнить → принять).

## 4. Приёмка

1. Полный pip freeze свежей/релизной portable в отчёте и в `portable-freeze-0.1.31.txt`.
2. Список constraints и обоснование исключений.
3. Негативный прогон нового теста (stdout).
4. Воспроизводимость: `compare_builds` / два `package-windows` с тем же `RUNTIME_FINGERPRINT`, либо O4 match к zip 0.1.31 + объяснение.
5. Зелёный CI (в т.ч. PS 5.1 и Package smoke).
6. Fingerprint линейки 0.1.31 (`dcf2082b…`) не менять; иначе — прямо сказать.

## 5. Риски

- Полный constraints при кривой версии может изменить состав/маркеры → O4; сверять с zip 0.1.31 через `gate_logic_fingerprint.py`.
- Локально Windows PS 5.1 нет — приёмка по CI.
- Не мержить без явного запроса заказчика в этом задании.
