jazz-scribe 0.1.38 — быстрый старт (Windows 10/11, без прав администратора)
======================================================================

1. Распакуйте этот zip в каталог пользователя, например:
     %USERPROFILE%\Apps\jazz-scribe\
   Не используйте Program Files и не запускайте установщик с UAC.

2. Скопируйте .env.example → .env рядом с jazz-scribe.cmd и задайте
   JAZZ_SDK_KEY и JAZZ_ROOM_URL (или ROOM_ID + ROOM_PASSWORD)
   только локально. Секреты не коммитьте и не присылайте в чат.

3. Проверка установки:
     jazz-scribe.cmd --self-check
   В отчёте должно быть:
     asr-whisper faster_whisper=…
     asr-gigaam gigaam=…

4. Модели ASR (веса не в zip — первый запуск качает):
     jazz-scribe.cmd --fetch-models --profile balanced
   RU по умолчанию (live / selftest --mode live): asr=auto → GigaAM v2_rnnt
   (~449 МиБ скачивание, ~2 ГБ RAM). Если GigaAM недоступен — Whisper medium.

4b. Опционально локальный LLM (Ollama, без admin; бинарник НЕ в zip):
     REM сначала заполните pin sha256 в packaging\ollama.manifest.json
     jazz-scribe.cmd llm ollama-install
     jazz-scribe.cmd llm ollama-serve
     jazz-scribe.cmd llm pull --model qwen2.5:1.5b-instruct-q4_K_M
   Дефолт protocol по-прежнему none. Подробности: docs\runbook\llm-local.md

4c. Opt-in jargon packs (не product default; узкий словарь уже в коде):
     config\asr_glossary.toml
     config\glossaries\manifest.toml
     config\glossaries\builtin\*.toml
     Пример:
       jazz-scribe.cmd glossary explain "кубер" --asr-glossary-file config\glossaries\manifest.toml

5. Живая запись (одна команда; RU auto уже по умолчанию):
     jazz-scribe.cmd live
   или явно:
     jazz-scribe.cmd live --asr auto --asr-profile balanced
   Ctrl+C → meetings\<дата-время>_<комната>\protocol.md
   Указатель на последнюю сессию: meetings\LATEST
   Список: jazz-scribe.cmd meetings list
   Лог bridge: logs\bridge-<session-id>.log
   Первый запуск GigaAM тянет веса (~449 МиБ). Whisper-fallback:
   models\faster-whisper\medium\ (~1.5 ГБ диск). При обрыве скачивания
   удалите повреждённый каталог моделей и повторите live.
   Опционально HF_TOKEN или HF_API_KEY в .env.
   Явно Whisper / low-memory:
     jazz-scribe.cmd live --asr faster_whisper --asr-profile balanced --asr-low-memory
   Справка по опциям (без сети/моделей):
     jazz-scribe.cmd --explain
     jazz-scribe.cmd --lang en --explain
     jazz-scribe.cmd live --explain --asr-profile
   Язык справки: --lang ru|en|auto (default ru). Полные таблицы:
   docs\cli-options-ru.md и docs\cli-options-en.md.

6. Селфтест живой комнаты (тот же auto/GigaAM):
     jazz-scribe.cmd selftest --mode live
   В selftest-report.md смотрите строку ASR: gigaam/v2_rnnt (не Whisper),
   если GigaAM установлен.

7. Мок без комнаты:
     jazz-scribe.cmd simulate --asr mock
     jazz-scribe.cmd live --mock --asr mock

8. Обновление с GitHub Releases (без admin):
     scripts\update-jazz-scribe.cmd
   Сохраняет models/, meetings/, logs/, runtime/browser, .env.
   Чем обновляться: scripts\update-jazz-scribe.cmd (по умолчанию -Mode auto:
   маленький logic-пакет ~0.4-3 MB, иначе полный zip). Первая установка —
   только полный jazz-scribe-*-win-x64.zip; после logic-обновления рантаймы
   не перекачиваются (модели/первый GigaAM — как при полной установке, если
   ещё не скачаны). При «отпечаток не совпал» — -Mode full.
   Подробности: docs\runbook\update-windows-ru.md
   Каналы релизов: docs\runbook\release-channels-ru.md

Подробности: docs\runbook\user-guide-ru.md
